"""Part of step 5: put the adapter into the base model, and write the Modelfile for Ollama.

    python training/merge.py

The app builds the training prompts, and Ollama adds the chat template around
them. It has to be the one from the training, so this step checks that.
"""

import argparse
import gc
import shutil

import torch
from common import OUTPUT
from peft import PeftModel
from train_qlora import BASE_MODEL
from transformers import AutoModelForCausalLM, AutoTokenizer

# The chat template of Qwen3 in Ollama's language. Ollama's own version for this model adds two line breaks after the
# system prompt, which the model has not seen in the training.
MODELFILE = '''FROM ./model-q4_K_M.gguf
TEMPLATE """{{- if or .System .Tools }}<|im_start|>system
{{ if .System }}{{ .System }}{{ if .Tools }}

{{ end }}{{ end }}
{{- if .Tools }}# Tools

You may call one or more functions to assist with the user query.

You are provided with function signatures within <tools></tools> XML tags:
<tools>
{{- range .Tools }}
{"type": "function", "function": {{ .Function }}}
{{- end }}
</tools>

For each function call, return a json object with function name and arguments within <tool_call></tool_call> XML tags:
<tool_call>
{"name": <function-name>, "arguments": <args-json-object>}
</tool_call>
{{- end -}}
<|im_end|>
{{ end }}
{{- range $i, $_ := .Messages }}
{{- $last := eq (len (slice $.Messages $i)) 1 -}}
{{- if eq .Role "user" }}<|im_start|>user
{{ .Content }}<|im_end|>
{{ else if eq .Role "assistant" }}<|im_start|>assistant
{{ if .Content }}{{ .Content }}{{ end }}
{{- if .ToolCalls }}
{{- range .ToolCalls }}
<tool_call>
{"name": "{{ .Function.Name }}", "arguments": {{ .Function.Arguments }}}
</tool_call>
{{- end }}
{{- end }}{{ if not $last }}<|im_end|>
{{ end }}
{{- else if eq .Role "tool" }}<|im_start|>user
<tool_response>
{{ .Content }}
</tool_response><|im_end|>
{{ end }}
{{- if and (ne .Role "assistant") $last }}<|im_start|>assistant
{{ end }}
{{- end }}"""
PARAMETER stop <|im_start|>
PARAMETER stop <|im_end|>
PARAMETER temperature 0.7
PARAMETER top_p 0.8
PARAMETER top_k 20
PARAMETER repeat_penalty 1
'''
EXPECTED = "<|im_start|>system\nS<|im_end|>\n<|im_start|>user\nU<|im_end|>\n<|im_start|>assistant\n"


def main(arguments: argparse.Namespace) -> None:
    tokenizer = AutoTokenizer.from_pretrained(arguments.base)
    messages = [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}]
    rendered = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    if rendered != EXPECTED:
        raise SystemExit(f"The Modelfile does not fit the chat template of the training:\n{rendered!r}")

    merged = OUTPUT / "merged"
    shutil.rmtree(merged, ignore_errors=True)
    model = AutoModelForCausalLM.from_pretrained(arguments.base, dtype=torch.bfloat16, device_map="cpu")
    model = PeftModel.from_pretrained(model, OUTPUT / "adapter").merge_and_unload()
    model.save_pretrained(merged, max_shard_size="4GB")
    tokenizer.save_pretrained(merged)
    del model
    gc.collect()
    (OUTPUT / "Modelfile").write_text(MODELFILE, encoding="utf-8", newline="\n")
    print(f"The merged model is in {merged}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default=BASE_MODEL)
    main(parser.parse_args())
