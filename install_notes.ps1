# Запускать внутри venv
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# Для RTX 5090 / CUDA 12.8 после установки зависимостей при необходимости:
python -m pip uninstall torch torchvision torchaudio -y
python -m pip install --pre torch torchvision torchaudio --index-url https://download.pytorch.org/whl/nightly/cu128

# Проверка GPU:
python -c "import torch; print(torch.__version__); print(torch.version.cuda); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0))"