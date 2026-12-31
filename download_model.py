"""Fetch the pinned public model files only. No account or remote code required."""
import subprocess,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
model_dir=Path(__file__).resolve().parent/'.models/qwen'
model_dir.mkdir(parents=True,exist_ok=True)
rev='50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b'
def download(n):
    f=model_dir/n
    if f.is_file() and f.stat().st_size: return
    tmp=str(f)+'.part'
    subprocess.run(['curl','-fsSL','--retry','3','--retry-delay','2','--connect-timeout','20','--speed-limit','8192','--speed-time','60','-C','-','-o',tmp,'https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit/resolve/'+rev+'/'+n],check=True)
    if n.endswith('safetensors'):assert os.path.getsize(tmp)==2263022417
    os.replace(tmp,f)
    print(n, f.stat().st_size,flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(download, 'model.safetensors config.json added_tokens.json chat_template.jinja generation_config.json merges.txt model.safetensors.index.json special_tokens_map.json tokenizer.json tokenizer_config.json vocab.json README.md'.split()))
