python -m venv .venv
call .venv\Scripts\activate.bat

:: CUDA 12.8 version
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
pip install -r requirements.txt

python run.py