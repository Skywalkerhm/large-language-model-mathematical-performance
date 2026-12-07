import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\src\readerplus\generator.py")
t=p.read_text(encoding="utf-8")
# add import RationaleSample
t=t.replace('from .types import GenerationResult','from .types import GenerationResult, RationaleSample',1)
method='''

    def generate_rationales(self, question: str, candidates, samples: int = 4,
                            max_new_tokens: int = 256, temperature: float = 0.7):
        if len(candidates) != 4:
            raise ValueError("NativeGenerator expects exactly four candidates")
        if samples < 1:
            raise ValueError("samples must be positive")
        started = time.perf_counter()
        self.last_input_tokens = 0
        self.last_generated_tokens = 0
        out = []
        for i in range(samples):
            order = ORDERS[i % len(ORDERS)]
            options = [candidates[j] for j in order]
            lines = "\\n".join(f"{j + 1}. ${c}$" for j, c in enumerate(options))
            prompt = (f"Problem: {question}\\nOptions:\\n{lines}\\n"
                      "Solve the problem. Reason step by step. Your last line must be exactly "
                      "'Final answer: N' where N is 1, 2, 3, or 4.")
            with self.native.lock:
                batch = self.native.tokenizer.apply_chat_template(
                    [{"role": "system", "content": "You are a careful mathematical assistant. Solve and choose one option."},
                     {"role": "user", "content": prompt}],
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
            match = re.search(r"Final answer:\\s*([1-4])", text, re.I)
            local = int(match.group(1)) - 1 if match else parse_option(text)
            answer = order[local] if local is not None else None
            out.append(RationaleSample(rationale=text, answer_index=answer, raw=text))
        self.last_seconds = time.perf_counter() - started
        return out
'''
if 'def generate_rationales' not in t:
    t=t.rstrip()+method+"\n"
p.write_text(t,encoding='utf-8')
print('added generate_rationales')
