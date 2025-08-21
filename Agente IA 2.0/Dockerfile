FROM python:3.10-slim

# Para logs coloridos e timezone, opcional
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=America/Sao_Paulo \
    # MUITO IMPORTANTE: garante que /app está no path de import
    PYTHONPATH=/app

WORKDIR /app

# Dependências do sistema (se precisar compilar libs; opcional)
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*

# Copia primeiro requirements para cachear melhor
COPY requirements* /app/
RUN pip install --no-cache-dir -r requirements.txt || pip install --no-cache-dir -r requirements

# Copia TODO o projeto (inclui 'core/', 'app/', etc)
COPY . /app

# Porta interna do backend
EXPOSE 8000

# Comando padrão (ajuste se seu app estiver em outro módulo)
# Aqui supõe que existe `app = FastAPI()` dentro de fernanda_backend.py
CMD ["uvicorn", "fernanda_backend:app", "--host", "0.0.0.0", "--port", "8000"]