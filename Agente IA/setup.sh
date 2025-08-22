#!/bin/bash

# 🎯 SETUP COMPLETO DA FERNANDA IA 2.0
# Execute com: bash setup.sh

echo "================================================"
echo "🚀 INICIANDO SETUP DA FERNANDA IA 2.0"
echo "================================================"

# Cores para output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 1. VERIFICAR DOCKER
echo -e "\n${YELLOW}📦 Verificando Docker...${NC}"
if ! command -v docker &> /dev/null; then
    echo -e "${RED}❌ Docker não instalado!${NC}"
    echo "Instale em: https://docs.docker.com/get-docker/"
    exit 1
fi

if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
    echo -e "${RED}❌ Docker Compose não instalado!${NC}"
    exit 1
fi

echo -e "${GREEN}✅ Docker encontrado${NC}"

# 2. CRIAR ESTRUTURA DE PASTAS
echo -e "\n${YELLOW}📁 Criando estrutura de pastas...${NC}"
mkdir -p Agente\ IA\ 2.0/{data,logs,app,core,utils,web,nginx}
mkdir -p evolution-whatsapp

echo -e "${GREEN}✅ Pastas criadas${NC}"

# 3. VERIFICAR .ENV
echo -e "\n${YELLOW}🔐 Verificando configuração...${NC}"
if [ ! -f "Agente IA 2.0/.env" ]; then
    echo -e "${RED}❌ Arquivo .env não encontrado!${NC}"
    echo "Criando .env de exemplo..."
    cp "Agente IA 2.0/.env.example" "Agente IA 2.0/.env" 2>/dev/null || {
        cat > "Agente IA 2.0/.env" << 'EOF'
# === API KEYS ===
GOOGLE_API_KEY=COLOQUE_SUA_KEY_AQUI
GEMINI_API_KEY=COLOQUE_SUA_KEY_AQUI
EVOLUTION_API_KEY=FERNANDA_SUPER_SECRET_KEY_123456
WEBHOOK_TOKEN=agenteia

# === EVOLUTION API ===
EVOLUTION_BASE_URL=http://localhost:8080
EVOLUTION_INSTANCE=fernanda_clinica

# === GOOGLE CALENDAR ===
GOOGLE_CREDENTIALS_PATH=credentials.json

# === SISTEMA ===
RUN_MODE=dev
ADMIN_WHATSAPP=5562994129470
EOF
    }
    echo -e "${YELLOW}⚠️  IMPORTANTE: Edite o arquivo .env com suas chaves!${NC}"
    read -p "Pressione ENTER após configurar o .env..."
fi

# 4. PARAR CONTAINERS ANTIGOS
echo -e "\n${YELLOW}🛑 Parando containers antigos...${NC}"
docker-compose -f "evolution-whatsapp/docker-compose.yml" down 2>/dev/null
docker-compose -f "Agente IA 2.0/docker-compose.yml" down 2>/dev/null

# 5. INICIAR EVOLUTION API
echo -e "\n${YELLOW}🚀 Iniciando Evolution API...${NC}"
cd evolution-whatsapp
docker-compose up -d

# Aguardar Evolution iniciar
echo -e "${YELLOW}⏳ Aguardando Evolution API inicializar (30s)...${NC}"
sleep 30

# Verificar se Evolution está rodando
if curl -s http://localhost:8080/manager > /dev/null; then
    echo -e "${GREEN}✅ Evolution API rodando!${NC}"
else
    echo -e "${RED}❌ Evolution API não respondeu${NC}"
    echo "Verifique os logs: docker logs evolution_api"
fi

cd ..

# 6. INICIAR FERNANDA BACKEND
echo -e "\n${YELLOW}🤖 Iniciando Fernanda IA Backend...${NC}"
cd "Agente IA 2.0"

# Build da imagem
docker-compose build

# Iniciar serviços
docker-compose up -d

# Aguardar backend iniciar
echo -e "${YELLOW}⏳ Aguardando Backend inicializar (15s)...${NC}"
sleep 15

# 7. VERIFICAR STATUS
echo -e "\n${YELLOW}🔍 Verificando status dos serviços...${NC}"

# Testar Evolution
if curl -s http://localhost:8080/manager > /dev/null; then
    echo -e "${GREEN}✅ Evolution API: OK (http://localhost:8080)${NC}"
else
    echo -e "${RED}❌ Evolution API: ERRO${NC}"
fi

# Testar Backend
if curl -s http://localhost/health > /dev/null; then
    echo -e "${GREEN}✅ Fernanda Backend: OK (http://localhost)${NC}"
else
    echo -e "${RED}❌ Fernanda Backend: ERRO${NC}"
fi

# Testar Interface Web
if curl -s http://localhost/ > /dev/null; then
    echo -e "${GREEN}✅ Interface Web: OK (http://localhost)${NC}"
else
    echo -e "${RED}❌ Interface Web: ERRO${NC}"
fi

# 8. CONFIGURAR EVOLUTION (CRIAR INSTÂNCIA)
echo -e "\n${YELLOW}📱 Configurando instância WhatsApp...${NC}"

# Criar instância na Evolution API
INSTANCE_RESPONSE=$(curl -s -X POST http://localhost:8080/instance/create \
  -H "apikey: FERNANDA_SUPER_SECRET_KEY_123456" \
  -H "Content-Type: application/json" \
  -d '{
    "instanceName": "fernanda_clinica",
    "qrcode": true,
    "integration": "WHATSAPP-BAILEYS"
  }')

if echo "$INSTANCE_RESPONSE" | grep -q "instance"; then
    echo -e "${GREEN}✅ Instância criada/encontrada${NC}"
    
    # Gerar QR Code
    echo -e "\n${YELLOW}📱 Gerando QR Code...${NC}"
    QR_RESPONSE=$(curl -s http://localhost:8080/instance/connect/fernanda_clinica \
      -H "apikey: FERNANDA_SUPER_SECRET_KEY_123456")
    
    if echo "$QR_RESPONSE" | grep -q "qrcode"; then
        echo -e "${GREEN}✅ QR Code disponível!${NC}"
        echo -e "${YELLOW}👉 Acesse: http://localhost:8080/manager${NC}"
        echo -e "${YELLOW}   Use a API Key: FERNANDA_SUPER_SECRET_KEY_123456${NC}"
    fi
else
    echo -e "${YELLOW}⚠️  Instância pode já existir ou houve erro${NC}"
fi

# 9. INSTRUÇÕES FINAIS
echo -e "\n================================================"
echo -e "${GREEN}🎉 SETUP CONCLUÍDO!${NC}"
echo -e "================================================\n"

echo -e "${YELLOW}📋 PRÓXIMOS PASSOS:${NC}"
echo ""
echo "1️⃣  ${GREEN}CONECTAR WHATSAPP:${NC}"
echo "   • Acesse: http://localhost:8080/manager"
echo "   • API Key: FERNANDA_SUPER_SECRET_KEY_123456"
echo "   • Escaneie o QR Code com seu WhatsApp"
echo ""
echo "2️⃣  ${GREEN}TESTAR INTERFACE:${NC}"
echo "   • Acesse: http://localhost"
echo "   • Use o teste local para validar"
echo ""
echo "3️⃣  ${GREEN}CONFIGURAR WEBHOOK:${NC}"
echo "   • No Evolution Manager, configure:"
echo "   • URL: http://host.docker.internal/webhook/evolution"
echo "   • Eventos: messages.upsert"
echo ""
echo "4️⃣  ${GREEN}MONITORAR LOGS:${NC}"
echo "   • Evolution: docker logs -f evolution_api"
echo "   • Backend: docker logs -f fernanda-backend"
echo ""
echo "5️⃣  ${GREEN}DEBUG:${NC}"
echo "   • Ver contexto: http://localhost:8000/debug/context/5562999999999"
echo "   • Health check: http://localhost:8000/health"
echo ""
echo -e "${RED}⚠️  IMPORTANTE:${NC}"
echo "   • Configure suas API Keys no arquivo .env"
echo "   • Mude RUN_MODE=prod quando for para produção"
echo ""
echo -e "${GREEN}✨ Fernanda IA está pronta para uso!${NC}"