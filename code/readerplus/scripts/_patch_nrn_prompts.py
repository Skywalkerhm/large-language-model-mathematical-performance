import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\src\readerplus\generator.py")
t=p.read_text(encoding="utf-8")
t=t.replace('''    def generate_analysis(self, question: str, candidates, max_new_tokens: int = 128,
                          temperature: float = 0.3) -> str:
        lines = "\\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
        prompt = (f"Problem: {question}\\nOptions:\\n{lines}\\n"
                  "Provide a brief analysis of the key mathematical facts, constraints, and likely pitfalls. "
                  "Do not choose a final option; only provide the basis for a decision.")''',
'''    def generate_analysis(self, question: str, candidates, max_new_tokens: int = 96,
                          temperature: float = 0.3) -> str:
        lines = "\\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
        prompt = (f"Problem: {question}\\nOptions:\\n{lines}\\n"
                  "Give 3-5 concise bullet points covering the key facts, constraints, and likely pitfalls. "
                  "Do not choose a final option; only provide the basis for a decision.")''',1)
t=t.replace('''    def generate_solution(self, question: str, candidates, selected_index: int, analysis: str = "",
                          max_new_tokens: int = 384, temperature: float = 0.7) -> str:''',
'''    def generate_solution(self, question: str, candidates, selected_index: int, analysis: str = "",
                          max_new_tokens: int = 768, temperature: float = 0.7) -> str:''',1)
t=t.replace('''                  "Write a complete multi-step derivation that justifies this selected answer. "
                  "Show the main steps and finish with 'Final answer: "''',
'''                  "Write a concise multi-step derivation (at most 6 steps) that justifies this selected answer. "
                  "Finish with exactly 'Final answer: "''',1)
p.write_text(t,encoding='utf-8')
print('patched analysis/solution prompt')
