import pathlib
root=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
p=root/"src/readerplus/types.py"
t=p.read_text(encoding="utf-8")
if 'class CandidateRationale' not in t:
    t=t.rstrip()+'''


@dataclass
class CandidateRationale:
    candidate_index: int
    rationale: str
    verdict: str | None
    raw: str
'''+'\n'
    p.write_text(t,encoding="utf-8")
p=root/"src/readerplus/generator.py"
t=p.read_text(encoding="utf-8")
t=t.replace('from .types import GenerationResult, RationaleSample','from .types import CandidateRationale, GenerationResult, RationaleSample',1)
method='''

    def generate_candidate_rationales(self, question: str, candidates, samples_per_candidate: int = 1,
                                      max_new_tokens: int = 128, temperature: float = 0.7):
        if len(candidates) != 4:
            raise ValueError("NativeGenerator expects exactly four candidates")
        if samples_per_candidate < 1:
            raise ValueError("samples_per_candidate must be positive")
        started = time.perf_counter()
        self.last_input_tokens = 0
        self.last_generated_tokens = 0
        out = []
        for i, candidate in enumerate(candidates):
            for _ in range(samples_per_candidate):
                prompt = (f"Problem: {question}\\nCandidate answer: ${candidate}$\\n"
                          "Check whether this candidate is correct. Reason step by step. "
                          "If it is inconsistent or wrong, explain why. End with exactly one line:\\n"
                          "Verdict: CORRECT\\n"
                          "or\\n"
                          "Verdict: INCORRECT")
                with self.native.lock:
                    batch = self.native.tokenizer.apply_chat_template(
                        [{"role": "system", "content": "You are a careful mathematical verifier. Check the given candidate."},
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
                match = re.search(r"Verdict:\\s*(CORRECT|INCORRECT)", text, re.I)
                verdict = match.group(1).upper() if match else None
                out.append(CandidateRationale(candidate_index=i, rationale=text, verdict=verdict, raw=text))
        self.last_seconds = time.perf_counter() - started
        return out
'''
if 'def generate_candidate_rationales' not in t:
    t=t.rstrip()+method+"\n"
p.write_text(t,encoding="utf-8")
print('added candidate-conditioned generator')
