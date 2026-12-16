"""Step 4: fine-tune the small model with QLoRA. Needs an Nvidia graphics card with 8 GB.

    python training/train_qlora.py
    python training/train_qlora.py --steps 20      # a short test of speed and memory

Can be stopped at any time: the next run goes on from the last checkpoint.
"""

import argparse
import json
import os
import time

# Otherwise Transformers fetches extra code from the web while it trains. Has to be set before it is imported.
os.environ.setdefault("USE_HUB_KERNELS", "NO")

import torch  # noqa: E402
from common import DATA, OUTPUT  # noqa: E402
from datasets import Dataset  # noqa: E402
from peft import LoraConfig, prepare_model_for_kbit_training  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig  # noqa: E402
from trl import SFTConfig, SFTTrainer  # noqa: E402

BASE_MODEL = "Qwen/Qwen3-4B-Instruct-2507"
RANK, ALPHA = 16, 32
LEARNING_RATE = 2e-4
MAX_LENGTH = 2048
# One example at a time fits into 8 GB; the gradients of 8 are added up before each step.
BATCH = 8
# PyTorch keeps freed memory for later. Once the card is full, Windows moves a part of it to the much slower main memory.
# With a limit, PyTorch tidies up before that happens.
MEMORY_LIMIT = 0.85
LAYERS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def load(split: str, tokenizer) -> Dataset:
    """Prompts and answers apart, so that the loss counts the words of the coach only."""
    rows, too_long = [], 0
    for line in (DATA / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
        messages = json.loads(line)["messages"]
        if len(tokenizer.apply_chat_template(messages, tokenize=True, return_dict=True)["input_ids"]) > MAX_LENGTH:
            too_long += 1
            continue
        rows.append({"prompt": messages[:-1], "completion": messages[-1:]})
    print(f"{split}: {len(rows)} examples, {too_long} left out because they are too long", flush=True)
    return Dataset.from_list(rows)


def main(arguments: argparse.Namespace) -> None:
    torch.cuda.set_per_process_memory_fraction(MEMORY_LIMIT)
    tokenizer = AutoTokenizer.from_pretrained(arguments.base)
    train, val = load("train", tokenizer), load("val", tokenizer)
    model = AutoModelForCausalLM.from_pretrained(
        arguments.base,
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
        ),
        dtype=torch.bfloat16,
        device_map={"": 0},
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, gradient_checkpointing_kwargs={"use_reentrant": False})
    is_test = arguments.steps > 0
    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=train,
        eval_dataset=None if is_test else val,
        peft_config=LoraConfig(
            r=RANK, lora_alpha=ALPHA, lora_dropout=0.05, target_modules=LAYERS, task_type="CAUSAL_LM"
        ),
        args=SFTConfig(
            output_dir=str(OUTPUT / ("speed-test" if is_test else "checkpoints")),
            num_train_epochs=arguments.epochs,
            max_steps=arguments.steps if is_test else -1,
            per_device_train_batch_size=1,
            per_device_eval_batch_size=1,
            gradient_accumulation_steps=BATCH,
            learning_rate=LEARNING_RATE,
            lr_scheduler_type="cosine",
            warmup_steps=0 if is_test else 10,
            max_length=MAX_LENGTH,
            bf16=True,
            gradient_checkpointing=True,
            gradient_checkpointing_kwargs={"use_reentrant": False},
            optim="adamw_8bit",
            logging_steps=1 if is_test else 10,
            eval_strategy="no" if is_test else "steps",
            eval_steps=50,
            save_strategy="no" if is_test else "steps",
            save_steps=50,
            save_total_limit=2,
            report_to="none",
            seed=1,
        ),
    )
    started = time.monotonic()
    checkpoints = [] if is_test else list((OUTPUT / "checkpoints").glob("checkpoint-*"))
    trainer.train(resume_from_checkpoint=bool(checkpoints))
    seconds = time.monotonic() - started
    memory = torch.cuda.max_memory_reserved() / 2**30
    print(f"{trainer.state.global_step} steps in {seconds:.0f} s, with up to {memory:.1f} GB of graphics memory")
    if is_test:
        steps = -(-len(train) // BATCH) * arguments.epochs
        print(f"All {steps} steps would take about {steps * seconds / trainer.state.global_step / 60:.0f} minutes")
        return
    trainer.save_model(str(OUTPUT / "adapter"))
    (OUTPUT / "training-log.json").write_text(json.dumps(trainer.state.log_history, indent=1), encoding="utf-8")
    print(f"The adapter is in {OUTPUT / 'adapter'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default=BASE_MODEL)
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--steps", type=int, default=0, help="only so many steps, to measure speed and memory")
    main(parser.parse_args())
