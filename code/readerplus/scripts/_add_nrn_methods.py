import pathlib
root=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
# 1) ReaderV3: optional decision-basis context.
p=root/"src/readerplus/reader.py"
t=p.read_text(encoding="utf-8")
t=t.replace('def score(self, question: str, candidates: Sequence[str]) -> ReaderDecision:',
            'def score(self, question: str, candidates: Sequence[str], analysis: str | None = None) -> ReaderDecision:',1)
t=t.replace('''        probs = torch.zeros(4)
        for order in self.orders:
            opts = [candidates[i] for i in order]
            features = self.encoder.encode(question, opts, include_question=True)''',
'''        probs = torch.zeros(4)
        context = question if not analysis else f"{question}\\nDecision basis:\\n{analysis}"
        for order in self.orders:
            opts = [candidates[i] for i in order]
            features = self.encoder.encode(context, opts, include_question=True)''',1)
p.write_text(t,encoding="utf-8")

# 2) NativeGenerator: analysis + final solution.
p=root/"src/readerplus/generator.py"
t=p.read_text(encoding="utf-8")
methods='''

    def _generate_text(self, system: str, user: str, max_new_tokens: int, temperature: float) -> str:
        with self.native.lock:
            batch = self.native.tokenizer.apply_chat_template(
                [{"role": "system", "content": system}, {"role": "user", "content": user}],
                tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
            encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
            generated = self.native.model.generate(
                input_ids=encoded, max_new_tokens=max_new_tokens, do_sample=True,
                temperature=temperature, top_p=self.top_p,
                pad_token_id=self.native.tokenizer.eos_token_id)
            output_ids = generated[0, encoded.shape[-1]:]
            text = self.native.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
            self.last_input_tokens += int(encoded.shape[-1])
            self.last_generated_tokens += int(output_ids.shape[-1])
        return text

    def generate_analysis(self, question: str, candidates, max_new_tokens: int = 128,
                          temperature: float = 0.3) -> str:
        lines = "\\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
        prompt = (f"Problem: {question}\\nOptions:\\n{lines}\\n"
                  "Provide a brief analysis of the key mathematical facts, constraints, and likely pitfalls. "
                  "Do not choose a final option; only provide the basis for a decision.")
        return self._generate_text("You are a careful mathematical analyst. Provide decision basis, not the final choice.",
                                   prompt, max_new_tokens, temperature)

    def generate_solution(self, question: str, candidates, selected_index: int, analysis: str = "",
                          max_new_tokens: int = 384, temperature: float = 0.7) -> str:
        lines = "\\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
        selected = candidates[selected_index]
        prompt = (f"Problem: {question}\\nOptions:\\n{lines}\\n"
                  f"The Reader has selected option {selected_index + 1}: ${selected}$.\\n"
                  f"Decision basis:\\n{analysis}\\n"
                  "Write a complete multi-step derivation that justifies this selected answer. "
                  "Show the main steps and finish with 'Final answer: "
                  f"{selected_index + 1}'.")
        return self._generate_text("You are a careful mathematical writer. Justify the Reader-selected answer with a complete derivation.",
                                   prompt, max_new_tokens, temperature)
'''
if 'def generate_analysis' not in t:
    t=t.rstrip()+methods+"\n"
p.write_text(t,encoding="utf-8")
print('patched reader/generator for N-R-N')
