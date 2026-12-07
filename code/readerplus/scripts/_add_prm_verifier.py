import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\src\readerplus\verifier.py")
t=p.read_text(encoding="utf-8")
add='''

class RationalePRMModel(nn.Module):
    def __init__(self, dim: int = 2560, hidden: int = 256) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.LayerNorm(dim * 4), nn.Linear(dim * 4, hidden), nn.GELU(), nn.Dropout(0.1),
            nn.Linear(hidden, 64), nn.GELU(), nn.Dropout(0.1), nn.Linear(64, 1))

    def forward(self, candidate, rationale):
        x = torch.cat((candidate, rationale, (candidate - rationale).abs(), candidate * rationale), dim=-1)
        return self.net(x).squeeze(-1)


class RationalePRMVerifier:
    """Trained rationale-level PRM for (question, candidate, rationale)."""

    def __init__(self, checkpoint=None):
        from .config import PACKAGE_ROOT
        from .rationale_features import RationaleEncoder
        from .runtime import get_native
        if checkpoint is None:
            checkpoint = PACKAGE_ROOT / "checkpoints" / "rationale_prm_v1_4b.pt"
        native = get_native()
        ckpt = torch.load(checkpoint, map_location="cpu", weights_only=True)
        self.model = RationalePRMModel(ckpt["feature_dim"], ckpt["hidden"])
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()
        self.encoder = RationaleEncoder(native.model, native.tokenizer, max_tokens=4096)

    @torch.inference_mode()
    def score(self, question: str, candidate: str, rationale: str) -> float:
        f = self.encoder.encode(question, candidate, rationale)
        logit = self.model(f.candidate[None, :], f.rationale[None, :])
        return float(torch.sigmoid(logit).item())
'''
# add imports torch/nn if missing
if 'import torch' not in t:
    t=t.replace('from typing import Protocol, Sequence\n','from typing import Protocol, Sequence\n\nimport torch\nfrom torch import nn\n',1)
if 'class RationalePRMModel' not in t:
    t=t.rstrip()+add+"\n"
p.write_text(t,encoding='utf-8')
print('added RationalePRMVerifier')
