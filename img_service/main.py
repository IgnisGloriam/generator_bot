from fastapi import FastAPI
from pydantic import BaseModel
from diffusers import StableDiffusionPipeline
import torch
import io
import base64

app = FastAPI()

# Берем легкую модель, чтобы работала быстро даже без мощной GPU
pipe = StableDiffusionPipeline.from_pretrained(
    "segmind/tiny-sd", 
    torch_dtype=torch.float32 # Если есть GPU в докере, смените на float16 и добавьте .to("cuda")
)

class ImageRequest(BaseModel):
    prompt: str

@app.post("/generate_image")
def generate_image(req: ImageRequest):
    image = pipe(req.prompt, num_inference_steps=20).images[0]
    
    # Конвертируем картинку в base64 для передачи по HTTP
    buffered = io.BytesIO()
    image.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
    
    return {"image_base64": img_str}