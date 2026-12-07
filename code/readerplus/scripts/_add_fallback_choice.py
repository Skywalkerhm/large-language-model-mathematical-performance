import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\src\readerplus\generator.py")
t=p.read_text(encoding="utf-8")
method='''

    def generate_choice_from_solution(self, question: str, candidates, solution: str,
                                      max_new_tokens: int = 8) -> str:
        lines = "\\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
        prompt = (f"Problem: {question}\\nOptions:\\n{lines}\\n"
                  "A partial solution is below. Based on it, return only the option number (1-4) "
                  "that is best supported. Do not explain.\\n"
                  f"Partial solution:\\n{solution}")
        with self.native.lock:
            batch = self.native.tokenizer.apply_chat_template(
                [{"role": "system", "content": "You are a careful mathematical judge. Return only the option number."},
                 {"role": "user", "content": prompt}],
                tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
            encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
            generated = self.native.model.generate(
                input_ids=encoded, max_new_tokens=max_new_tokens, do_sample=False,
                pad_token_id=self.native.tokenizer.eos_token_id)
            output_ids = generated[0, encoded.shape[-1]:]
            text = self.native.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
            self.last_input_tokens += int(encoded.shape[-1])
            self.last_generated_tokens += int(output_ids.shape[-1])
        return text
'''
if 'def generate_choice_from_solution' not in t:
    t=t.rstrip()+method+"\n"
p.write_text(t,encoding='utf-8')
print('added fallback choice method')
