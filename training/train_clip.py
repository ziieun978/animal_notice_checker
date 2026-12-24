"""같은 동물의 사진 2장이 가까워지게 CLIP이나 DINOv2를 추가 학습한다.
서버에서 실행: python train_clip.py 또는 python train_clip.py dinov2 (server/train, server/val 폴더 옆에 둔다)"""
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import torch
import torch.nn.functional as F
from PIL import Image
from torchvision import transforms as T
from transformers import CLIPVisionModelWithProjection, Dinov2Model

DATA = Path("server")
# 이름: (모델 종류, 내려받을 모델). 가장 좋은 모델은 "이름_best" 폴더에 저장한다
MODELS = {"clip": (CLIPVisionModelWithProjection, "openai/clip-vit-base-patch32"),
          "dinov2": (Dinov2Model, "facebook/dinov2-base")}
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
EPOCHS = 15
BATCH = 128  # 한 번에 보는 공고 수. 나머지 127마리가 오답 보기가 된다
LR = 1e-5  # 이미 배운 것을 잊지 않게 작게 둔다
TEMPERATURE = 0.05

to_tensor = [T.ToTensor(), T.Normalize([0.4815, 0.4578, 0.4082], [0.2686, 0.2613, 0.2758])]
BICUBIC = T.InterpolationMode.BICUBIC
# 학습할 때는 자르기, 뒤집기, 밝기를 조금씩 바꿔 외우지 못하게 한다
train_view = T.Compose([T.RandomResizedCrop(224, scale=(0.6, 1), interpolation=BICUBIC),
                        T.RandomHorizontalFlip(), T.ColorJitter(0.3, 0.3, 0.2), *to_tensor])
test_view = T.Compose([T.Resize((224, 224), interpolation=BICUBIC), *to_tensor])
# CLIP 기준으로 맞춘 색 값을 DINOv2가 배운 기준(평균 0.485 0.456 0.406, 표준편차 0.229 0.224 0.225)으로 바꾼다
to_dinov2 = T.Normalize([(0.485 - 0.4815) / 0.2686, (0.456 - 0.4578) / 0.2613, (0.406 - 0.4082) / 0.2758],
                        [0.229 / 0.2686, 0.224 / 0.2613, 0.225 / 0.2758])


def get_ids(folder):
    return sorted({path.stem[:-2] for path in folder.glob("*.jpg")})


def load(pool, folder, ids, k, view):
    """공고들의 k번째 사진을 한 묶음으로 읽는다."""
    def read(i):
        with Image.open(folder / f"{i}_{k}.jpg") as image:
            return view(image.convert("RGB"))
    return torch.stack(list(pool.map(read, ids))).to(DEVICE)


def embed(model, images):
    with torch.autocast(DEVICE, dtype=torch.bfloat16):
        if isinstance(model, Dinov2Model):
            vectors = model(pixel_values=to_dinov2(images)).pooler_output
        else:
            vectors = model(pixel_values=images).image_embeds
    return F.normalize(vectors.float(), dim=-1)


@torch.no_grad()
def evaluate(model, pool, folder):
    """사진 1로 찾았을 때 같은 동물의 사진 2가 1등, 5등 안에 든 비율"""
    model.eval()
    ids = get_ids(folder)
    first, second = [
        torch.cat([embed(model, load(pool, folder, ids[s:s + BATCH], k, test_view))
                   for s in range(0, len(ids), BATCH)])
        for k in (1, 2)]
    scores = first @ second.T
    rank = (scores > scores.diag()[:, None]).sum(1)  # 정답보다 점수가 높은 사진 수
    return (rank < 1).float().mean().item(), (rank < 5).float().mean().item()


def main(name):
    model_class, pretrained = MODELS[name]
    random.seed(42)
    torch.manual_seed(42)
    model = model_class.from_pretrained(pretrained).to(DEVICE)
    if name == "dinov2":
        model.gradient_checkpointing_enable()  # 조금 느려지는 대신 GPU 메모리를 아낀다. 계산 결과는 같다
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.05)
    ids = get_ids(DATA / "train")

    with ThreadPoolExecutor(8) as pool:
        top1, top5 = evaluate(model, pool, DATA / "val")
        print(f"학습 전: 1등 {top1:.1%}, 5등 안 {top5:.1%}", flush=True)
        best = (top5, top1)

        for epoch in range(1, EPOCHS + 1):
            model.train()
            random.shuffle(ids)
            losses = []
            for s in range(0, len(ids) - BATCH + 1, BATCH):
                batch = ids[s:s + BATCH]
                first, second = [embed(model, load(pool, DATA / "train", batch, k, train_view)) for k in (1, 2)]
                scores = first @ second.T / TEMPERATURE
                answer = torch.arange(len(batch), device=DEVICE)  # n번째 사진의 짝은 n번째
                loss = (F.cross_entropy(scores, answer) + F.cross_entropy(scores.T, answer)) / 2
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
                losses.append(loss.item())

            top1, top5 = evaluate(model, pool, DATA / "val")
            mark = ""
            if (top5, top1) > best:
                best = (top5, top1)
                model.save_pretrained(f"{name}_best")  # 가장 좋은 모델 하나만 남긴다
                mark = " <- 저장"
            print(f"{epoch}/{EPOCHS}: loss {sum(losses) / len(losses):.3f}, "
                  f"1등 {top1:.1%}, 5등 안 {top5:.1%}{mark}", flush=True)

    print(f"가장 좋은 점수: 1등 {best[1]:.1%}, 5등 안 {best[0]:.1%}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "clip")
