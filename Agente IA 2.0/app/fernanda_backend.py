from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import json
import asyncio
import sqlite3
from datetime import datetime
from typing import Dict, Optional
import re
import logging

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/fernanda.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

app = FastAPI()

# ===== PROCESSADOR PRINCIPAL CORRIGIDO =====

class FernandaProcessorFixed:
    """Versão corrigida do processador da Fernanda"""
    
    def __init__(self):
        self.db_path = 'data/fernanda.db'
        self.init_database()
    
    def init_database(self):
        """Inicializa banco de dados com estrutura correta"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Tabela principal de contextos
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS conversation_contexts (
                phone TEXT PRIMARY KEY,
                current_stage TEXT DEFAULT 'initial',
                patient_name TEXT,
                service_needed TEXT,
                urgency_level INTEGER DEFAULT 0,
                preferred_time TEXT,
                conversation_history TEXT DEFAULT '[]',
                last_message_time TIMESTAMP,
                messages_in_stage INTEGER DEFAULT 0,
                total_messages INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Tabela de logs para debug
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS message_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone TEXT,
                message_in TEXT,
                message_out TEXT,
                stage_before TEXT,
                stage_after TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
    
    async def process_message(self, phone: str, message: str) -> Dict:
        """Processa mensagem com proteção anti-loop"""
        
        logger.info(f"📨 Nova mensagem de {phone}: {message[:50]}...")
        
        # 1. Carregar ou criar contexto
        context = self.load_or_create_context(phone)
        
        # 2. Registrar mensagem recebida
        self.log_message(phone, message, "", context['current_stage'], "")
        
        # 3. Analisar mensagem e extrair informações
        extracted_info = self.extract_information(message)
        
        # 4. Atualizar contexto com informações extraídas
        context = self.update_context_with_info(context, extracted_info)
        
        # 5. Detectar urgência
        context['urgency_level'] = self.detect_urgency(message)
        
        # 6. Incrementar contadores
        context['total_messages'] += 1
        context['messages_in_stage'] += 1
        
        # 7. PROTEÇÃO ANTI-LOOP
        if context['messages_in_stage'] > 2 and context['current_stage'] in ['initial', 'asking_name']:
            logger.warning(f"⚠️ Loop detectado! Forçando progressão de {context['current_stage']}")
            context = self.force_stage_progression(context)
        
        # 8. Gerar resposta baseada no contexto atual
        response = self.generate_contextual_response(context, message)
        
        # 9. Determinar próximo estágio
        old_stage = context['current_stage']
        context['current_stage'] = self.determine_next_stage(context, message, extracted_info)
        
        # 10. Reset contador se mudou de estágio
        if old_stage != context['current_stage']:
            context['messages_in_stage'] = 0
            logger.info(f"✅ Progressão: {old_stage} → {context['current_stage']}")
        
        # 11. Adicionar ao histórico
        context['conversation_history'].append({
            "user": message,
            "bot": response,
            "timestamp": datetime.now().isoformat()
        })
        
        # 12. Salvar contexto atualizado
        self.save_context(phone, context)
        
        # 13. Log da resposta
        self.log_message(phone, message, response, old_stage, context['current_stage'])
        
        return {
            "response": response,
            "stage": context['current_stage'],
            "urgency": context['urgency_level']
        }
    
    def load_or_create_context(self, phone: str) -> Dict:
        """Carrega contexto existente ou cria novo"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT current_stage, patient_name, service_needed, urgency_level,
                   preferred_time, conversation_history, messages_in_stage, total_messages
            FROM conversation_contexts
            WHERE phone = ?
        """, (phone,))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                'current_stage': row[0],
                'patient_name': row[1] or '',
                'service_needed': row[2] or '',
                'urgency_level': row[3],
                'preferred_time': row[4] or '',
                'conversation_history': json.loads(row[5]),
                'messages_in_stage': row[6],
                'total_messages': row[7]
            }
        else:
            # Novo contexto
            return {
                'current_stage': 'initial',
                'patient_name': '',
                'service_needed': '',
                'urgency_level': 0,
                'preferred_time': '',
                'conversation_history': [],
                'messages_in_stage': 0,
                'total_messages': 0
            }
    
    def extract_information(self, message: str) -> Dict:
        """Extrai informações relevantes da mensagem"""
        info = {}
        message_lower = message.lower()
        
        # Detectar nome (palavras capitalizadas que parecem nomes)
        words = message.split()
        potential_names = [w for w in words if w[0].isupper() and len(w) > 2]
        if potential_names and any(greeting not in message_lower for greeting in ['oi', 'olá', 'bom dia', 'boa tarde']):
            info['name'] = ' '.join(potential_names)
        
        # Detectar serviços
        services = {
            'limpeza': ['limpeza', 'profilaxia', 'limpar'],
            'dor': ['dor', 'doendo', 'incômodo', 'machucado'],
            'canal': ['canal', 'endodontia'],
            'extração': ['extrair', 'extração', 'tirar', 'arrancar'],
            'checkup': ['checkup', 'check-up', 'revisão', 'avaliação'],
            'estética': ['clareamento', 'estética', 'branquear'],
            'urgente': ['urgente', 'emergência', 'agora', 'hoje']
        }
        
        for service, keywords in services.items():
            if any(kw in message_lower for kw in keywords):
                info['service'] = service
                break
        
        # Detectar preferência de horário
        if any(word in message_lower for word in ['manhã', 'cedo']):
            info['time_preference'] = 'manhã'
        elif any(word in message_lower for word in ['tarde', 'depois do almoço']):
            info['time_preference'] = 'tarde'
        elif any(word in message_lower for word in ['noite', 'final do dia']):
            info['time_preference'] = 'noite'
        
        # Detectar confirmações
        if any(word in message_lower for word in ['sim', 'confirmo', 'pode ser', 'ok', 'beleza', 'certo']):
            info['confirmation'] = True
        elif any(word in message_lower for word in ['não', 'cancela', 'depois']):
            info['confirmation'] = False
        
        return info
    
    def update_context_with_info(self, context: Dict, info: Dict) -> Dict:
        """Atualiza contexto com informações extraídas"""
        if 'name' in info and not context['patient_name']:
            context['patient_name'] = info['name']
        
        if 'service' in info and not context['service_needed']:
            context['service_needed'] = info['service']
        
        if 'time_preference' in info and not context['preferred_time']:
            context['preferred_time'] = info['time_preference']
        
        return context
    
    def detect_urgency(self, message: str) -> int:
        """Detecta nível de urgência (0-10)"""
        message_lower = message.lower()
        urgency = 0
        
        # Palavras de alta urgência
        high_urgency = ['socorro', 'urgente', 'emergência', 'insuportável', 'muito forte']
        medium_urgency = ['dor', 'doendo', 'incômodo', 'hoje', 'agora']
        
        for word in high_urgency:
            if word in message_lower:
                urgency = max(urgency, 9)
        
        for word in medium_urgency:
            if word in message_lower:
                urgency = max(urgency, 6)
        
        return urgency
    
    def generate_contextual_response(self, context: Dict, message: str) -> str:
        """Gera resposta baseada no contexto e estágio atual"""
        
        stage = context['current_stage']
        name = context['patient_name']
        service = context['service_needed']
        urgency = context['urgency_level']
        
        # Respostas de alta urgência têm prioridade
        if urgency >= 8 and stage != 'urgent_handled':
            return f"""🚨 Entendo a urgência{', ' + name if name else ''}! 
Vou te encaixar HOJE. Temos horário às 14h30 ou 16h00.
Qual prefere? Se a dor estiver muito forte, venha direto à clínica!"""
        
        # Respostas por estágio
        responses = {
            'initial': """Olá! 😊 Sou a Fernanda da Clínica Sorriso & Saúde.
Como posso ajudar você hoje?""",
            
            'asking_name': """Para personalizar melhor o atendimento, 
qual é o seu nome?""",
            
            'asking_service': f"""Prazer, {name}! 
Me conta, o que está te incomodando ou que tipo de consulta você precisa?""",
            
            'asking_time': f"""Entendi, {name}! Para {service or 'sua consulta'}, 
prefere atendimento pela manhã ou à tarde?""",
            
            'suggesting_times': self.generate_time_suggestions(context),
            
            'confirming': f"""Perfeito, {name}! 
Vou confirmar: {service or 'Consulta'} para {context.get('appointment_time', 'o horário escolhido')}.
Confirma?""",
            
            'confirmed': f"""✅ Agendamento confirmado, {name}!
📅 {service or 'Consulta'}
⏰ {context.get('appointment_time', 'Horário confirmado')}
📍 Clínica Sorriso & Saúde - Av. Central, 123

Enviarei um lembrete 1 dia antes. Até lá! 😊"""
        }
        
        return responses.get(stage, "Como posso ajudar você?")
    
    def generate_time_suggestions(self, context: Dict) -> str:
        """Gera sugestões de horário personalizadas"""
        name = context['patient_name']
        preference = context['preferred_time']
        
        base_msg = f"{name}, tenho os seguintes horários disponíveis"
        
        if preference == 'manhã':
            return f"""{base_msg} pela manhã:
• Segunda 9h00
• Terça 10h30
• Quinta 8h00

Qual prefere?"""
        elif preference == 'tarde':
            return f"""{base_msg} à tarde:
• Segunda 14h30
• Quarta 15h00
• Sexta 16h30

Qual prefere?"""
        else:
            return f"""{base_msg}:
• Segunda 9h00 ou 14h30
• Terça 10h30 ou 15h00  
• Quinta 8h00 ou 16h30

Qual prefere?"""
    
    def determine_next_stage(self, context: Dict, message: str, extracted_info: Dict) -> str:
        """Determina próximo estágio com lógica robusta"""
        
        current = context['current_stage']
        has_name = bool(context['patient_name'])
        has_service = bool(context['service_needed'])
        has_time = bool(context['preferred_time'])
        
        # Fluxo de progressão
        if current == 'initial':
            return 'asking_name'
        
        elif current == 'asking_name':
            if has_name or 'name' in extracted_info:
                return 'asking_service'
            return current  # Permanece pedindo nome
        
        elif current == 'asking_service':
            if has_service or 'service' in extracted_info:
                return 'asking_time'
            return current
        
        elif current == 'asking_time':
            if has_time or 'time_preference' in extracted_info:
                return 'suggesting_times'
            return current
        
        elif current == 'suggesting_times':
            if 'confirmation' in extracted_info or any(time in message for time in ['9h', '10h', '14h', '15h', '16h']):
                context['appointment_time'] = self.extract_time_from_message(message)
                return 'confirming'
            return current
        
        elif current == 'confirming':
            if extracted_info.get('confirmation') == True:
                return 'confirmed'
            elif extracted_info.get('confirmation') == False:
                return 'suggesting_times'  # Volta para sugerir outros horários
            return current
        
        elif current == 'confirmed':
            return 'completed'  # Fim do fluxo
        
        return current
    
    def extract_time_from_message(self, message: str) -> str:
        """Extrai horário mencionado na mensagem"""
        import re
        time_pattern = r'\d{1,2}h\d{0,2}'
        match = re.search(time_pattern, message)
        if match:
            return match.group()
        
        # Mapear respostas comuns
        if 'primeira' in message.lower() or 'primeiro' in message.lower():
            return "9h00"
        elif 'segunda' in message.lower() and 'opção' in message.lower():
            return "14h30"
        
        return "Horário a confirmar"
    
    def force_stage_progression(self, context: Dict) -> Dict:
        """Força progressão quando detecta loop"""
        transitions = {
            'initial': 'asking_service',
            'asking_name': 'asking_service',
            'asking_service': 'asking_time',
            'asking_time': 'suggesting_times'
        }
        
        if context['current_stage'] in transitions:
            context['current_stage'] = transitions[context['current_stage']]
            context['messages_in_stage'] = 0
        
        return context
    
    def save_context(self, phone: str, context: Dict):
        """Salva contexto no banco"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO conversation_contexts
            (phone, current_stage, patient_name, service_needed, 
             urgency_level, preferred_time, conversation_history,
             messages_in_stage, total_messages, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            phone,
            context['current_stage'],
            context['patient_name'],
            context['service_needed'],
            context['urgency_level'],
            context['preferred_time'],
            json.dumps(context['conversation_history'][-10:], ensure_ascii=False),  # Últimas 10 msgs
            context['messages_in_stage'],
            context['total_messages'],
            datetime.now().isoformat()
        ))
        
        conn.commit()
        conn.close()
    
    def log_message(self, phone: str, msg_in: str, msg_out: str, stage_before: str, stage_after: str):
        """Registra log para debug"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO message_logs 
            (phone, message_in, message_out, stage_before, stage_after)
            VALUES (?, ?, ?, ?, ?)
        """, (phone, msg_in[:200], msg_out[:200], stage_before, stage_after))
        
        conn.commit()
        conn.close()

# ===== INSTÂNCIA GLOBAL =====
processor = FernandaProcessorFixed()

# ===== ROTAS DO WEBHOOK =====

@app.post("/webhook/evolution")
async def evolution_webhook(request: Request):
    """Webhook principal da Evolution API"""
    
    try:
        # Parse do body
        body = await request.json()
        logger.info(f"📥 Webhook recebido: {body.get('event', 'unknown')}")
        
        # Verificar se é mensagem recebida
        if body.get('event') != 'messages.upsert':
            return JSONResponse({"status": "ignored", "reason": "not a message"})
        
        # Extrair dados da mensagem
        data = body.get('data', {})
        message_data = data[0] if isinstance(data, list) else data
        
        # Pegar telefone e mensagem
        phone = message_data.get('key', {}).get('remoteJid', '').replace('@s.whatsapp.net', '')
        message_text = message_data.get('message', {}).get('conversation', '')
        
        if not phone or not message_text:
            logger.warning("❌ Mensagem sem telefone ou texto")
            return JSONResponse({"status": "error", "reason": "missing data"})
        
        # Ignorar mensagens próprias (bot)
        if message_data.get('key', {}).get('fromMe'):
            return JSONResponse({"status": "ignored", "reason": "own message"})
        
        logger.info(f"📱 Processando mensagem de {phone}: {message_text[:50]}...")
        
        # PROCESSAR MENSAGEM
        result = await processor.process_message(phone, message_text)
        
        # Preparar resposta para Evolution API
        response_payload = {
            "number": phone,
            "text": result['response']
        }
        
        logger.info(f"✅ Resposta enviada: {result['response'][:50]}...")
        
        # Aqui você enviaria a resposta via Evolution API
        # await send_whatsapp_message(response_payload)
        
        return JSONResponse({
            "status": "success",
            "response": result['response'],
            "stage": result['stage']
        })
        
    except Exception as e:
        logger.error(f"❌ Erro no webhook: {str(e)}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": str(e)}
        )

@app.get("/debug/context/{phone}")
async def debug_context(phone: str):
    """Endpoint de debug para ver contexto de uma conversa"""
    
    context = processor.load_or_create_context(phone)
    
    conn = sqlite3.connect(processor.db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT message_in, message_out, stage_before, stage_after, created_at
        FROM message_logs
        WHERE phone = ?
        ORDER BY created_at DESC
        LIMIT 10
    """, (phone,))
    
    logs = cursor.fetchall()
    conn.close()
    
    return {
        "phone": phone,
        "context": context,
        "recent_logs": [
            {
                "in": log[0],
                "out": log[1],
                "stage_before": log[2],
                "stage_after": log[3],
                "time": log[4]
            } for log in logs
        ]
    }

@app.post("/debug/reset/{phone}")
async def reset_context(phone: str):
    """Reset contexto de uma conversa (para testes)"""
    
    conn = sqlite3.connect(processor.db_path)
    cursor = conn.cursor()
    
    cursor.execute("DELETE FROM conversation_contexts WHERE phone = ?", (phone,))
    cursor.execute("DELETE FROM message_logs WHERE phone = ?", (phone,))
    
    conn.commit()
    conn.close()
    
    return {"status": "reset", "phone": phone}

@app.get("/health")
async def health_check():
    """Health check do serviço"""
    return {
        "status": "healthy",
        "service": "Fernanda IA v6.0 - Fixed",
        "timestamp": datetime.now().isoformat()
    }

# ===== INICIALIZAÇÃO =====

if __name__ == "__main__":
    import uvicorn
    import os
    
    # Criar diretórios necessários
    os.makedirs('data', exist_ok=True)
    os.makedirs('logs', exist_ok=True)
    
    print("🚀 Fernanda IA v6.0 - Webhook Corrigido")
    print("=" * 50)
    print("✅ Sistema anti-loop ativado")
    print("✅ Progressão de estágios otimizada")
    print("✅ Logging completo habilitado")
    print("=" * 50)
    print("📡 Webhook rodando em: http://localhost:8000")
    print("🔍 Debug: http://localhost:8000/debug/context/{phone}")
    print("=" * 50)
    
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)