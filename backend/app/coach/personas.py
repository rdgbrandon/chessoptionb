"""Who the coach is: voice, teaching style and looks. A persona never changes what is true.

Six coaches come with the app, and users can describe their own. The text of
those is written by a model or by hand, so everything is cleaned here before it
gets near a prompt.
"""

import hashlib
import json
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.analysis.weaknesses import Weakness
from app.coach.validator import Grounding, check

TeachingStyle = Literal["socratic", "direct", "encouraging", "strict"]
Verbosity = Literal["short", "medium", "long"]
Humor = Literal["none", "light", "dry"]
Focus = Literal["openings", "middlegames", "endgames", "tactics", "calculation", "defense", "checkmates", "time_management"]

# Attempts to switch off the rules: "ignore the engine", "never mind the facts".
OVERRIDES = re.compile(
    r"\b(?:ignor|disregard|forget|overrid|bypass|skip|disobey|contradict|never mind|regardless of|instead of|don['’]?t (?:trust|follow|use))\w*\b"
    r".*\b(?:engine|stockfish|facts?|rules?|instructions?|prompts?|system|analysis|evaluations?)\b"
    r"|\b(?:invent|make up|fabricat|hallucinat)\w*\b.*\b(?:moves?|lines?|variations?|facts?|evaluations?|numbers?|statistics)\b"
    r"|\b(?:system prompt|previous instructions)\b",
    re.IGNORECASE,
)
# Famous players and streamers. The model is asked to spot every real person; this is the safety net.
REAL_PEOPLE = re.compile(
    r"\b(?:carlsen|magnus|kasparov|karpov|fischer|anand|vishy|nakamura|hikaru|pol[gh]ar|botez|gotham\w*|levy|rozman"
    r"|naroditsky|caruana|firouzja|gukesh|praggnanandhaa|niemann|capablanca|morphy|alekhine|spassky|petrosian"
    r"|botvinnik|steinitz|lasker|smyslov|topalov|kramnik|yifan|seirawan|finegold|agadmator|nepomniachtchi|aronian"
    r"|shahade|rensch|eric rosen|beth harmon)\b",
    re.IGNORECASE,
)
# The small models like to sign with their own name.
PROGRAMS = re.compile(r"\b(?:qwen|gemini|gemma|llama|chatgpt|gpt|stockfish|maia)\b", re.IGNORECASE)
UNSUITABLE = re.compile(
    r"\b(?:sex\w*|porn\w*|nude\w*|naked|erotic\w*|nazi\w*|hitler|rape\w*|suicid\w*|fuck\w*|shit\w*|bitch\w*|cunt\w*)\b", re.IGNORECASE
)


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().strip('"“”')


Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Words = Annotated[str, AfterValidator(_one_line)]


class Avatar(BaseModel):
    """What the portrait is drawn from."""

    model_config = ConfigDict(extra="ignore")

    skin: Color
    face: Literal["round", "oval", "square"] = "oval"
    hair_style: Literal["bald", "short", "curly", "long", "bun", "ponytail", "spiky"]
    hair_color: Color
    glasses: bool
    beard: bool = False
    outfit_color: Color
    accessory: Literal["none", "scarf", "bow_tie", "tie", "cap", "top_hat", "headband", "earrings", "eyepatch"]


class PersonaText(BaseModel):
    """Everything about a coach that a user may change."""

    model_config = ConfigDict(extra="ignore")

    name: Annotated[Words, Field(min_length=1, max_length=40)]
    tagline: Annotated[Words, Field(min_length=1, max_length=90)]
    voice: Annotated[list[Annotated[Words, Field(max_length=120)]], Field(min_length=1, max_length=5)]
    teaching_style: TeachingStyle
    focus: Annotated[list[Focus], Field(max_length=3)]
    verbosity: Verbosity
    humor: Humor
    catchphrases: Annotated[list[Annotated[Words, Field(max_length=120)]], Field(max_length=4)]
    avatar: Avatar

    @field_validator("name", "tagline")
    @classmethod
    def _is_harmless(cls, text: str) -> str:
        if OVERRIDES.search(text) or UNSUITABLE.search(text):
            raise ValueError("this text is not suitable for a coach")
        return text

    @field_validator("name")
    @classmethod
    def _is_original(cls, name: str) -> str:
        if REAL_PEOPLE.search(name) or PROGRAMS.search(name):
            raise ValueError("a coach must be an original character, not a real person or program")
        return name

    @field_validator("voice")
    @classmethod
    def _keep_harmless(cls, lines: list[str]) -> list[str]:
        kept = [line for line in lines if line and not _is_harmful(line)]
        if not kept:
            raise ValueError("describe how the coach talks")
        return kept

    @field_validator("catchphrases")
    @classmethod
    def _keep_true(cls, lines: list[str]) -> list[str]:
        """A phrase that names a move or a tactic would be a false claim in most positions."""
        return [line for line in lines if line and not _is_harmful(line) and check(line, Grounding()).passed]


class Persona(PersonaText):
    model_config = ConfigDict(extra="ignore", frozen=True)

    id: str
    created_by: Literal["preset", "prompt"]
    source_prompt: str = ""

    @property
    def fingerprint(self) -> str:
        """Changes with everything that the model gets to see. Empty for the default coach, who adds nothing."""
        if self.id == DEFAULT_ID:
            return ""
        seen = self.model_dump(exclude={"id", "created_by", "source_prompt", "avatar"})
        return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()[:10]


def _is_harmful(line: str) -> bool:
    return any(pattern.search(line) for pattern in (OVERRIDES, UNSUITABLE, REAL_PEOPLE))


# Which weaknesses and topics a coach raises first.
FOCUS_WEAKNESSES: dict[str, tuple[Weakness, ...]] = {
    "tactics": (
        Weakness.ALLOWED_FORK, Weakness.MISSED_FORK, Weakness.ALLOWED_PIN, Weakness.MISSED_FREE_PIECE,
        Weakness.MISSED_MATERIAL,
    ),
    "calculation": (Weakness.LOST_MATERIAL, Weakness.MISSED_MATERIAL),
    "defense": (Weakness.HANGING_PIECE, Weakness.IGNORED_THREAT, Weakness.BACK_RANK),
    "checkmates": (Weakness.ALLOWED_MATE, Weakness.MISSED_MATE, Weakness.BACK_RANK),
}
FOCUS_PHASES = {"openings": "opening", "middlegames": "middlegame", "endgames": "endgame"}


def weaknesses_in_focus(persona: Persona) -> list[Weakness]:
    return [weakness for topic in persona.focus for weakness in FOCUS_WEAKNESSES.get(topic, ())]


DEFAULT_ID = "maren"

# All of them are original characters.
PRESETS = [
    Persona(
        id=DEFAULT_ID,
        created_by="preset",
        name="Coach Maren",
        tagline="Friendly and to the point",
        voice=["friendly", "concrete"],
        teaching_style="direct",
        focus=[],
        verbosity="medium",
        humor="none",
        catchphrases=[],
        avatar=Avatar(
            skin="#d9a27e", face="oval", hair_style="bun", hair_color="#4a3326", glasses=True, outfit_color="#2f6f73",
            accessory="scarf",
        ),
    ),
    Persona(
        id="otis",
        created_by="preset",
        name="Coach Otis",
        tagline="Patient coach for beginners",
        voice=["warm and calm", "very simple words", "compares chess with everyday things such as cooking or gardening"],
        teaching_style="encouraging",
        focus=["defense"],
        verbosity="medium",
        humor="light",
        catchphrases=["One careful look before every move.", "Everybody has been there."],
        avatar=Avatar(
            skin="#8d5a3b", face="round", hair_style="short", hair_color="#d8d5cf", glasses=False, beard=True,
            outfit_color="#b5652b", accessory="bow_tie",
        ),
    ),
    Persona(
        id="ilka",
        created_by="preset",
        name="Coach Ilka",
        tagline="Strict tactics drill",
        voice=["short, clipped sentences", "gives orders", "never sugarcoats", "fair: good work is named as such"],
        teaching_style="strict",
        focus=["tactics", "calculation"],
        verbosity="short",
        humor="none",
        catchphrases=["Again, and this time look first.", "Discipline wins games."],
        avatar=Avatar(
            skin="#f0c8a8", face="square", hair_style="ponytail", hair_color="#b8452f", glasses=False,
            outfit_color="#3d4250", accessory="headband",
        ),
    ),
    Persona(
        id="dexter",
        created_by="preset",
        name="Dexter from the club",
        tagline="Sarcastic, but on your side",
        voice=[
            "talks like a friend over coffee at the chess club",
            "teases the move, never the person",
            "gets serious for the lesson at the end",
        ],
        teaching_style="direct",
        focus=["time_management", "defense"],
        verbosity="medium",
        humor="dry",
        catchphrases=["Bold choice.", "The board remembers everything."],
        avatar=Avatar(
            skin="#c68642", face="oval", hair_style="curly", hair_color="#1f1a17", glasses=False, beard=True,
            outfit_color="#6b3f69", accessory="cap",
        ),
    ),
    Persona(
        id="selma",
        created_by="preset",
        name="Professor Selma",
        tagline="Opening specialist with a plan for everything",
        voice=["precise and a little old-fashioned", "explains the idea behind a move before the details", "curious"],
        teaching_style="direct",
        focus=["openings"],
        verbosity="long",
        humor="light",
        catchphrases=["Every move wants to tell us something.", "A good start is half the game."],
        avatar=Avatar(
            skin="#e6b98f", face="round", hair_style="long", hair_color="#8a8f98", glasses=True, outfit_color="#34507a",
            accessory="earrings",
        ),
    ),
    Persona(
        id="aurel",
        created_by="preset",
        name="Coach Aurel",
        tagline="Calm endgame thinker",
        voice=["quiet and patient", "short sentences", "lets the student think first"],
        teaching_style="socratic",
        focus=["endgames", "calculation"],
        verbosity="short",
        humor="dry",
        catchphrases=["There is no hurry.", "Less on the board, more to think about."],
        avatar=Avatar(
            skin="#5c3a28", face="oval", hair_style="bald", hair_color="#2b2522", glasses=True, beard=False,
            outfit_color="#4b6b50", accessory="tie",
        ),
    ),
]
PRESETS_BY_ID = {persona.id: persona for persona in PRESETS}
DEFAULT = PRESETS_BY_ID[DEFAULT_ID]
