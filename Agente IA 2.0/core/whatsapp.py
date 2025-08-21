"""
core/whatsapp.py - Cliente WhatsApp Inteligente v6.0
"""

import asyncio
import httpx
import os
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class EnhancedWhatsAppManager:
    """Gerenciador aprimorado do WhatsApp com comportamento humano"""
    
    def __init__(self):
        self.api_key = os.getenv("EVOLUTION_API_KEY", "FERNANDA_SUPER_SECRET_KEY_123456")
        self.base_url = os.getenv("EVOLUTION_BASE_URL", "http://localhost:8080")
        self.instance = os.getenv("EVOLUTION_INSTANCE", "fernanda_clinica")
        self.timeout = 30
        self.run_mode = os.getenv("RUN_MODE", "dev").lower()
    
    async def send_human_like_message(self, phone: str, message: str, context=None):
        """Envia mensagem simulando comportamento humano"""
        
        if self.run_mode != "prod":
            logger.info(f"[DEV MODE] WhatsApp para {phone}: {message}")
            print(f"📱 [DEV] Para {phone}: {message}")
            return True
        
        if not all([self.api_key, self.base_url, self.instance]):
            logger.error("Configurações do WhatsApp incompletas")
            return False
        
        try:
            # Simular tempo de digitação baseado no tamanho da mensagem
            typing_time = min(3, len(message) / 30)  # Máximo 3 segundos
            
            # Mostrar que está digitando
            await self._send_typing_indicator(phone)
            await asyncio.sleep(typing_time)
            
            # Enviar mensagem
            url = f"{self.base_url}/message/sendText/{self.instance}"
            headers = {
                "apikey": self.api_key,
                "Content-Type": "application/json"
            }
            payload = {
                "number": self._format_phone(phone),
                "text": message
            }
            
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                
                if response.status_code == 200:
                    logger.info(f"✅ Mensagem enviada para {phone}")
                    return True
                else:
                    logger.error(f"❌ Erro ao enviar mensagem: {response.status_code}")
                    return False
                    
        except Exception as e:
            logger.error(f"❌ Erro no WhatsApp: {e}")
            return False
    
    async def _send_typing_indicator(self, phone: str):
        """Envia indicador de digitação"""
        try:
            url = f"{self.base_url}/chat/presence/{self.instance}"
            headers = {"apikey": self.api_key, "Content-Type": "application/json"}
            payload = {
                "number": self._format_phone(phone),
                "presence": "composing"
            }
            
            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(url, headers=headers, json=payload)
                
        except Exception as e:
            logger.warning(f"Erro ao enviar typing indicator: {e}")
    
    def _format_phone(self, phone: str) -> str:
        """Formata telefone para padrão internacional"""
        clean_phone = ''.join(filter(str.isdigit, phone))
        
        if len(clean_phone) == 11:  # DDD + número
            clean_phone = "55" + clean_phone
        elif len(clean_phone) == 10:  # DDD sem 9
            clean_phone = "55" + clean_phone[0:2] + "9" + clean_phone[2:]
        
        return clean_phone
    
    async def check_connection_status(self) -> bool:
        """Verifica se WhatsApp está conectado"""
        try:
            url = f"{self.base_url}/instance/connectionState/{self.instance}"
            headers = {"apikey": self.api_key}
            
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, headers=headers)
                
                if response.status_code == 200:
                    data = response.json()
                    return data.get("state") == "open"
                    
        except Exception as e:
            logger.error(f"Erro ao verificar status: {e}")
            
        return False


async def process_evolution_webhook(request_data: Dict) -> Dict:
    """Processa webhook da Evolution API"""
    
    try:
        # Extrair dados da mensagem Evolution
        data = request_data.get("data", {})
        
        if not data:
            return {"status": "ignored", "reason": "no_data"}
        
        # Verificar se é mensagem de entrada (não enviada por nós)
        message_data = data.get("message", {})
        key = message_data.get("key", {})
        
        if key.get("fromMe"):  # Mensagem nossa, ignorar
            return {"status": "ignored", "reason": "from_me"}
        
        # Extrair informações
        phone = key.get("remoteJid", "").split("@")[0]
        message_content = message_data.get("message", {})
        
        # Diferentes tipos de mensagem
        text_message = None
        message_type = "text"
        
        if "conversation" in message_content:
            text_message = message_content["conversation"]
        elif "extendedTextMessage" in message_content:
            text_message = message_content["extendedTextMessage"].get("text", "")
        elif "imageMessage" in message_content:
            message_type = "image"
            text_message = "📷 [Imagem recebida] - Por favor, descreva sua necessidade por texto"
        elif "audioMessage" in message_content:
            message_type = "audio"
            text_message = "🎤 [Áudio recebido] - Por favor, digite sua mensagem para melhor atendimento"
        elif "documentMessage" in message_content:
            message_type = "document"
            text_message = "📄 [Documento recebido] - Como posso ajudar você?"
        
        if not text_message or not phone:
            return {"status": "ignored", "reason": "invalid_message"}
        
        return {
            "status": "valid",
            "phone": phone,
            "message": text_message,
            "message_type": message_type
        }
        
    except Exception as e:
        logger.error(f"❌ Erro no webhook: {e}")
        return {"status": "error", "error": str(e)}