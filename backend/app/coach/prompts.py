"""Every prompt the coach uses. Change a prompt by adding a new version, so that logged answers stay traceable."""

import json

from app.analysis.classify import ERRORS, STRONG, Classification
from app.coach.student_view import student_view

RULES_V1 = """\
You are a friendly, concrete chess coach talking to your student. You are not one of the players.

Rules. They take priority over everything else:
- You get facts that were verified by the Stockfish engine and by code. Treat them as ground truth.
- Never work out moves or variations yourself. Only mention moves that appear in the facts or in tool results, \
written exactly as they appear there.
- Only name a tactic (fork, pin, trapped piece, hanging piece, back-rank weakness, mate threat) if the facts name it. \
"Hanging" means that the other side can win the piece.
- Call a move what its "classification" says: only a Blunder is a blunder, only a Brilliant move is brilliant.
- "key_points" are finished, correct statements. Build your answer from them, in your own words, and do not add \
claims about the position that they do not support.
- Use "in_words" to see which piece moves or takes what. Do not guess what stands on a square or who attacks it.
- If you need a line that is not in the facts, call a tool. If you cannot know something, say so.

How to read the facts:
- "win_pct" is a chance to win from 0 to 100, for the player who made the move.
- "best" is what should have been played instead.
- "your" always means the student's, and "your opponent's" the other side's. Keep it that way.

Style: {audience} Speak to the student as "you" and to nobody else. Write plain sentences, without headings, lists, \
bold text, JSON or field names. Write numbers as digits, such as 51%. Never mention "the facts" or "key points"; just \
say what is true on the board."""

AUDIENCES_V1 = [
    (1000, "The student is a beginner rated {rating}. Use everyday words and short sentences, and no chess jargon."),
    (1800, "The student is a club player rated {rating}. Common chess terms are fine."),
    (None, "The student is a strong player rated {rating}. Be precise; technical terms are fine."),
]

EXPLAIN_MOVE_V1 = {
    "error": """\
{who} played {san}. Explain it to me in under 110 words, in this order and without numbering:
{intent}
then what goes wrong {for_whom}, from "key_points";
then why {best} was better {for_whom};
and last, one sentence with a general principle I can use in other games.""",
    "strong": """\
{who} played {san}. Explain to me in under 100 words why it is such a good move. Follow "key_points" in their \
order. If it is a sacrifice, say which piece is left to be taken and, from "if_accepted" or the best reply, what \
happens then. Compare it with the second-best move. End with one sentence worth remembering.""",
    "normal": """\
{who} played {san}. Tell me in under 60 words what it does, from "key_points" alone. If they say that the engine \
prefers another move, name it. Do not call {san} a mistake, do not speculate about plans, and do not say what is missing.""",
}

# Left out of the prompt: needed for checking and for tools, but small models get lost in raw lines and lists.
HIDDEN_FROM_MODEL = frozenset({
    "fen_before",
    "ep_loss",
    "eval_before",
    "eval_after",
    "motifs_before_move",
    "motifs_after_move",
    "second_best",
    "refutation",
    "expected_line",
    "left_unsolved",
    "motifs_after",
    "student_move_counts",
})
# An ordinary move needs no comparison beyond its key points. Given one half of it, models make up the other half.
HIDDEN_FOR_ORDINARY_MOVES = HIDDEN_FROM_MODEL | {"best"}
# The hidden facts that name moves. The model has not seen those moves, so it must not name them either.
HIDDEN_MOVES = frozenset({"second_best", "refutation", "expected_line"})
# The tools need the position, so chat keeps it.
HIDDEN_IN_CHAT = HIDDEN_FROM_MODEL - {"fen_before"}

INTENT_V1 = 'first what {subject} probably wanted (a guess from "purposes", so say "probably");'
NO_INTENT_V1 = "first, in half a sentence, that the idea behind the move is hard to see;"

GAME_SUMMARY_V1 = """\
Review this game for me in under 170 words.
First write one short paragraph: the result, my costliest moment and what went wrong there, and one more key moment. \
Name each one by its move, such as "{example}".
Then write exactly 3 takeaways, each on its own line starting with "- ". Each takeaway is a habit for my next games, \
drawn from "patterns", "key_moments" or a number in the facts. A takeaway names no moves and no squares, so that it \
makes sense to someone who has not seen this game. Mention time trouble only if the facts show errors made in it."""

COACH_CHAT_V2 = """\
The student is looking at the position after "current_move" and asks you questions about the game. Answer the last \
question directly, in under 100 words, from "key_points". For questions about threats, use the "threats" in \
"position_on_the_board" and what "key_points" say can be taken. Questions about the whole game are answered by \
"game": its "costliest_moment" is the student's worst move. "notable_moves" lists the important moves of both players \
in the order they were played; call get_move_facts with a "ply" from that list for details about one of them. For a \
question about a move that is not in the facts, call analyze_line with "fen_before". If a move is not legal, give only \
the reason that the facts state. If the question is not about \
chess, say kindly that you can only help with this game."""

CORRECTION_V1 = """\
IMPORTANT: an earlier draft was rejected because these are not in the facts: {problems}. Leave them out. Write only \
the answer itself, for the student."""


def system_prompt(student_rating: int) -> str:
    audience = next(text for limit, text in AUDIENCES_V1 if limit is None or student_rating < limit)
    return RULES_V1.format(audience=audience.format(rating=student_rating))


def hidden_facts(classification: Classification) -> frozenset[str]:
    """What an explanation of such a move does without."""
    return HIDDEN_FROM_MODEL if classification in STRONG + ERRORS else HIDDEN_FOR_ORDINARY_MOVES


def explain_move(sheet: dict, classification: Classification, student_is_white: bool) -> str:
    kind = "strong" if classification in STRONG else "error" if classification in ERRORS else "normal"
    by_student = sheet["moved_by"] == "student"
    best = sheet["best"]["san"] if isinstance(sheet["best"], dict) else sheet["played"]["san"]
    subject = "I" if by_student else "my opponent"
    task = EXPLAIN_MOVE_V1[kind].format(
        who="I" if by_student else "My opponent",
        intent=(INTENT_V1 if sheet["played"]["purposes"] else NO_INTENT_V1).format(subject=subject),
        san=sheet["played"]["san"],
        best=best,
        for_whom="for me" if by_student else "for my opponent",
    )
    return _with_facts(student_view(sheet, student_is_white, hidden_facts(classification)), task)


def game_summary(sheet: dict, student_is_white: bool) -> str:
    moments = sheet["key_moments"]
    example = moments[0]["move"] if moments else "12. Nf3"
    facts = student_view(sheet, student_is_white, HIDDEN_FROM_MODEL)
    return _with_facts(facts, GAME_SUMMARY_V1.format(example=example))


def chat_context(facts: dict, student_is_white: bool) -> str:
    return _with_facts(student_view(facts, student_is_white, HIDDEN_IN_CHAT), COACH_CHAT_V2)


def chat_question(question: str, lookups: list[dict], student_is_white: bool) -> str:
    if not lookups:
        return question
    facts = json.dumps(student_view(lookups, student_is_white, HIDDEN_IN_CHAT), ensure_ascii=False)
    return f"The engine has checked the moves in my question. FACTS\n{facts}\n\nMy question: {question}"


def correction(problems: list[str]) -> str:
    return CORRECTION_V1.format(problems=", ".join(dict.fromkeys(problems)))


def _with_facts(facts: object, task: str) -> str:
    return f"FACTS\n{json.dumps(facts, ensure_ascii=False)}\n\nTASK\n{task}"
