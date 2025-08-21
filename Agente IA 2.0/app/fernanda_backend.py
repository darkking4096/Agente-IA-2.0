"""
Fernanda IA - Backend v6.0 Completo
Sistema inteligente com IA avançada, WhatsApp real e Calendar integrado
"""

import os
import json
import asyncio
import sqlite3
import logging
import sys
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from pathlib import Path

from fastapi import FastAPI, Request, Header, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import httpx
import pandas as pd
from dotenv import load_dotenv
import google.generativeai as genai

# Importar nossos módulos criados
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.memory import SmartConversationContext, IntelligentInfoExtractor, SmartConversationFlow
from core.whatsapp import EnhancedWhatsAppManager, process_evolution_webhook
from core.calendar_integration import GoogleCalendarManager

# === CONFIGURAÇÃO ===
load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Chaves e configurações
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
WEBHOOK_TOKEN = os.getenv("WEBHOOK_TOKEN", "")
EVOLUTION_API_KEY = os.getenv("EVOLUTION_API_KEY", "FERNANDA_SUPER_SECRET_KEY_123456")
EVOLUTION_BASE_URL = os.getenv("EVOLUTION_BASE_URL", "http://localhost:8080")
EVOLUTION_INSTANCE = os.getenv("EVOLUTION_INSTANCE", "fernanda_clinica")
RUN_MODE = os.getenv("RUN_MODE", "dev").lower()
ADMIN_WHATSAPP = os.getenv("ADMIN_WHATSAPP", "")

# Verificar API Key do Gemini
if not GOOGLE_API_KEY:
    logger.warning("⚠️ GOOGLE_API_KEY não configurada no .env!")
else:
    genai.configure(api_key=GOOGLE_API_KEY)

# === FASTAPI APP ===
app = FastAPI(
    title="Fernanda IA v6.0",
    description="Sistema inteligente de atendimento com IA avançada",
    version="6.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# === INICIALIZAÇÃO DO BANCO ===
def init_database():
    """Inicializa o banco de dados com todas as tabelas necessárias"""
    Path("data").mkdir(exist_ok=True)
    
    conn = sqlite3.connect('data/fernanda.db')
    cursor = conn.cursor()
    
    # Tabela de contextos inteligentes (principal)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS smart_contexts (
            phone TEXT PRIMARY KEY,
            session_id TEXT,
            collected_info TEXT,
            conversation_history TEXT,
            last_intent TEXT,
            urgency_level INTEGER DEFAULT 0,
            booking_stage TEXT DEFAULT 'initial',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Tabela de pacientes (compatibilidade)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Tabela de agendamentos (compatibilidade)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            service TEXT NOT NULL,
            specialty TEXT,
            urgency_level INTEGER DEFAULT 0,
            scheduled_date TEXT,
            scheduled_time TEXT,
            status TEXT DEFAULT 'confirmed',
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            confirmed_at TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES patients (id)
        )
    ''')
    
    # Tabela de métricas
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT,
            action TEXT,
            response_time REAL,
            success BOOLEAN,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()

init_database()

# === INSTÂNCIAS GLOBAIS ===
whatsapp_manager = EnhancedWhatsAppManager()
calendar_manager = GoogleCalendarManager()

# === CARREGAMENTO DE CONFIGURAÇÕES ===
def load_clinic_config() -> Dict[str, Any]:
    """Carrega configurações da clínica"""
    try:
        with open('clinica_config.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return {"clinic_name": "Clínica Sorriso & Saúde"}

def load_knowledge_base() -> pd.DataFrame:
    """Carrega base de conhecimento"""
    try:
        return pd.read_csv('knowledge_base.csv')
    except:
        # Base padrão se arquivo não existir
        return pd.DataFrame([
            {"servico": "Limpeza", "especialidade": "Clínica Geral", 
             "palavras_chave": "limpeza,profilaxia", "urgencia": "Baixo", "duracao_min": 45},
            {"servico": "Consulta", "especialidade": "Clínica Geral",
             "palavras_chave": "consulta,avaliação", "urgencia": "Baixo", "duracao_min": 30},
            {"servico": "Urgência", "especialidade": "Endodontia", 
             "palavras_chave": "dor,urgente,emergência", "urgencia": "Alto", "duracao_min": 60}
        ])

CLINIC_CONFIG = load_clinic_config()
KNOWLEDGE_BASE = load_knowledge_base()

# === GERAÇÃO DE RESPOSTAS OTIMIZADA ===
async def generate_smart_response(
    context: SmartConversationContext,
    extracted_info: Dict,
    action: str,
    available_slots: List = None
) -> str:
    """Gera resposta inteligente usando Gemini otimizado"""
    
    # Respostas diretas para ações comuns (mais rápido)
    quick_responses = {
        "initial_greeting": "Olá! 😊 Sou a Fernanda da Clínica Sorriso & Saúde. Como posso ajudar você hoje?",
        "collect_name_urgent": "Entendo a urgência! Para agilizar, qual é seu nome?",
        "collect_name": "Para personalizar melhor o atendimento, qual é seu nome?",
    }
    
    if action in quick_responses:
        return quick_responses[action]
    
    # Para ações complexas, usar IA
    if not GOOGLE_API_KEY:
        return "Como posso ajudar você? 😊"
    
    # Construir prompt otimizado
    name = context.collected_info.get('name', 'não informado')
    service = context.collected_info.get('service', 'não definido')
    urgency = context.urgency_level
    
    # Slots disponíveis para sugestão
    slots_text = ""
    if available_slots:
        slots_text = "Horários disponíveis: " + ", ".join([
            f"{slot['date_display']} às {slot['start_time']}" 
            for slot in available_slots[:3]
        ])
    
    # Prompt enxuto e eficiente
    prompt = f"""Você é Fernanda, assistente da Clínica Sorriso & Saúde.

CONTEXTO:
- Nome: {name}
- Serviço: {service}
- Urgência (0-10): {urgency}
- Ação: {action}

{slots_text}

INSTRUÇÕES:
- Seja natural e empática
- Máximo 2 frases
- Use o nome quando souber
- Para urgências (8+), seja rápida
- Para agendamentos, sugira horários específicos

Resposta:"""

    try:
        model = genai.GenerativeModel(
            model_name="gemini-1.5-flash",
            generation_config={
                "temperature": 0.7,
                "top_p": 0.9,
                "max_output_tokens": 150,
            }
        )
        
        response = await asyncio.to_thread(model.generate_content, prompt)
        return response.text.strip()
        
    except Exception as e:
        logger.error(f"Erro no Gemini: {e}")
        
        # Fallback inteligente
        fallback_responses = {
            "collect_service": f"Oi {name}! Me conta, o que está incomodando ou que tipo de consulta precisa?",
            "suggest_available_times": f"Para {service}, temos horários disponíveis. Qual prefere?",
            "offer_emergency_slot": f"Vou encaixar você hoje mesmo! Consegue vir às 14:30?",
            "confirm_booking": f"Vou confirmar: {name} para {service}. Está correto?"
        }
        
        return fallback_responses.get(action, "Como posso ajudar você? 😊")

# === PROCESSAMENTO PRINCIPAL ===
async def process_message_v6(phone: str, message: str) -> Dict[str, Any]:
    """Versão 6.0 - Processamento completo e inteligente"""
    
    start_time = datetime.now()
    logger.info(f"📱 Mensagem de {phone}: {message}")
    
    try:
        # 1. Carregar contexto inteligente
        context = SmartConversationContext.load_from_database(phone)
        
        # 2. Extrair informações da mensagem
        extractor = IntelligentInfoExtractor()
        extracted_info = extractor.extract_all_info(message, context)
        
        logger.info(f"🔍 Extraído: {extracted_info}")
        
        # 3. Determinar próxima ação
        flow_manager = SmartConversationFlow()
        next_action = flow_manager.determine_next_action(context, extracted_info)
        
        logger.info(f"🎯 Ação: {next_action}")
        
        # 4. Atualizar estágio
        flow_manager.update_booking_stage(context, next_action)
        
        # 5. Buscar horários se necessário
        available_slots = []
        if next_action in ['suggest_available_times', 'offer_emergency_slot']:
            specialty = context.collected_info.get('service', 'Clínica Geral')
            available_slots = await calendar_manager.suggest_smart_slots(
                specialty=specialty,
                urgency_level=context.urgency_level,
                days_ahead=7 if context.urgency_level < 8 else 1
            )
        
        # 6. Gerar resposta
        ai_response = await generate_smart_response(
            context, extracted_info, next_action, available_slots
        )
        
        # 7. Salvar no banco compatível (pacientes/agendamentos)
        patient_id = await save_patient_compatibility(context)
        appointment_id = None
        
        # 8. Criar agendamento se confirmado
        if (next_action == "confirm_booking" and 
            extracted_info.get('confirmation') == 'sim' and 
            available_slots):
            
            appointment_id = await create_appointment_from_context(
                context, available_slots[0], patient_id
            )
            
            if appointment_id:
                ai_response += f"\n\n✅ Agendamento confirmado! Número: #{appointment_id}"
        
        # 9. Salvar interação
        context.add_interaction(message, ai_response, extracted_info)
        context.save_to_database()
        
        # 10. Calcular tempo de resposta
        response_time = (datetime.now() - start_time).total_seconds()
        
        return {
            "phone": phone,
            "message": message,
            "response": ai_response,
            "action": next_action,
            "context": context.collected_info,
            "urgency_level": context.urgency_level,
            "booking_stage": context.booking_stage,
            "appointment_id": appointment_id,
            "available_slots": available_slots,
            "response_time": response_time
        }
        
    except Exception as e:
        logger.error(f"❌ Erro no processamento: {e}")
        return {
            "phone": phone,
            "message": message,
            "response": "Desculpe, tive um problema técnico. Pode tentar novamente?",
            "error": str(e)
        }

# === FUNÇÕES AUXILIARES ===
async def save_patient_compatibility(context: SmartConversationContext) -> int:
    """Salva paciente no formato compatível com v5.0"""
    conn = sqlite3.connect('data/fernanda.db')
    cursor = conn.cursor()
    
    name = context.collected_info.get('name', 'Não informado')
    
    cursor.execute('''
        INSERT OR IGNORE INTO patients (phone, name)
        VALUES (?, ?)
    ''', (context.phone, name))
    
    cursor.execute('SELECT id FROM patients WHERE phone = ?', (context.phone,))
    patient_id = cursor.fetchone()[0]
    
    # Atualizar nome se foi fornecido
    if name != 'Não informado':
        cursor.execute('''
            UPDATE patients SET name = ?, updated_at = CURRENT_TIMESTAMP 
            WHERE phone = ?
        ''', (name, context.phone))
    
    conn.commit()
    conn.close()
    
    return patient_id

async def create_appointment_from_context(
    context: SmartConversationContext, 
    selected_slot: Dict, 
    patient_id: int
) -> Optional[int]:
    """Cria agendamento a partir do contexto"""
    
    try:
        # Criar no Google Calendar
        appointment_datetime = datetime.fromisoformat(selected_slot['datetime'])
        
        calendar_event_id = await calendar_manager.create_appointment(
            specialty=context.collected_info.get('service', 'Clínica Geral'),
            patient_name=context.collected_info.get('name', 'Paciente'),
            patient_phone=context.phone,
            start_datetime=appointment_datetime,
            duration_minutes=60,
            notes=context.collected_info.get('current_issue', '')
        )
        
        # Salvar no banco local
        conn = sqlite3.connect('data/fernanda.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO appointments 
            (patient_id, service, specialty, urgency_level, 
             scheduled_date, scheduled_time, status, notes, confirmed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            patient_id,
            context.collected_info.get('service', 'Consulta'),
            context.collected_info.get('service', 'Clínica Geral'),
            context.urgency_level,
            appointment_datetime.strftime('%Y-%m-%d'),
            appointment_datetime.strftime('%H:%M'),
            'confirmed',
            f"Calendar ID: {calendar_event_id}",
            datetime.now().isoformat()
        ))
        
        appointment_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        logger.info(f"✅ Agendamento criado: {appointment_id}")
        return appointment_id
        
    except Exception as e:
        logger.error(f"❌ Erro ao criar agendamento: {e}")
        return None

async def save_metrics(phone: str, action: str, response_time: float, success: bool):
    """Salva métricas de performance"""
    try:
        conn = sqlite3.connect('data/fernanda.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO metrics (phone, action, response_time, success)
            VALUES (?, ?, ?, ?)
        ''', (phone, action, response_time, success))
        
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Erro ao salvar métricas: {e}")

# === ENDPOINTS ===
@app.get("/")
async def health_check():
    return {
        "status": "online",
        "version": "6.0",
        "features": ["Smart Memory", "WhatsApp 24/7", "Google Calendar", "Intelligent Extraction"],
        "ai": "Gemini 1.5 Flash - Optimized"
    }

@app.get("/api/status")
async def system_status():
    """Status detalhado do sistema"""
    conn = sqlite3.connect('data/fernanda.db')
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM smart_contexts")
    total_conversations = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM appointments WHERE status = 'confirmed'")
    total_appointments = cursor.fetchone()[0]
    
    conn.close()
    
    # Verificar status WhatsApp
    whatsapp_status = "configured" if EVOLUTION_API_KEY else "not_configured"
    
    # Verificar status Calendar
    calendar_status = "active" if calendar_manager.service else "not_configured"
    
    return {
        "status": "operational",
        "stats": {
            "total_conversations": total_conversations,
            "confirmed_appointments": total_appointments,
            "active_conversations": 0,  # Implementar cache se necessário
        },
        "ai_status": "active" if GOOGLE_API_KEY else "missing_api_key",
        "whatsapp_status": whatsapp_status,
        "calendar_status": calendar_status,
        "run_mode": RUN_MODE
    }

@app.post("/webhook")
async def webhook_handler_v6(
    request: Request, 
    background_tasks: BackgroundTasks,
    x_webhook_token: Optional[str] = Header(None)
):
    """Webhook v6.0 - Completamente otimizado"""
    
    start_time = datetime.now()
    
    # Validação de token
    if WEBHOOK_TOKEN and x_webhook_token != WEBHOOK_TOKEN:
        return JSONResponse({"error": "Invalid token"}, status_code=401)
    
    try:
        data = await request.json()
        
        # Processar webhook da Evolution API
        webhook_result = await process_evolution_webhook(data)
        
        if webhook_result["status"] != "valid":
            return webhook_result
        
        phone = webhook_result["phone"]
        message = webhook_result["message"]
        
        # Processar mensagem
        result = await process_message_v6(phone, message)
        
        # Enviar resposta via WhatsApp (em background)
        background_tasks.add_task(
            whatsapp_manager.send_human_like_message,
            phone,
            result["response"]
        )
        
        # Salvar métricas (em background)
        response_time = (datetime.now() - start_time).total_seconds()
        background_tasks.add_task(
            save_metrics, 
            phone, 
            result.get("action", "unknown"), 
            response_time, 
            True
        )
        
        return {
            "status": "processed",
            "phone": phone,
            "action": result.get("action"),
            "response_time": f"{response_time:.2f}s"
        }
        
    except Exception as e:
        logger.error(f"❌ Erro no webhook: {e}")
        return {"status": "error", "error": str(e)}

@app.get("/api/analytics")
async def analytics_v6():
    """Analytics melhorados"""
    conn = sqlite3.connect('data/fernanda.db')
    cursor = conn.cursor()
    
    # Estatísticas gerais
    cursor.execute("SELECT COUNT(*) FROM smart_contexts")
    total_conversations = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM smart_contexts WHERE booking_stage = 'completed'")
    completed_bookings = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM appointments WHERE status = 'confirmed'")
    confirmed_appointments = cursor.fetchone()[0]
    
    # Métricas de performance
    cursor.execute("SELECT AVG(response_time) FROM metrics WHERE success = 1")
    avg_response_time = cursor.fetchone()[0] or 0
    
    cursor.execute("SELECT COUNT(*) * 100.0 / (SELECT COUNT(*) FROM metrics) FROM metrics WHERE success = 1")
    success_rate = cursor.fetchone()[0] or 0
    
    conn.close()
    
    conversion_rate = (completed_bookings / total_conversations * 100) if total_conversations > 0 else 0
    
    return {
        "overview": {
            "total_conversations": total_conversations,
            "completed_bookings": completed_bookings,
            "confirmed_appointments": confirmed_appointments,
            "conversion_rate": f"{conversion_rate:.1f}%",
            "avg_response_time": f"{avg_response_time:.2f}s",
            "success_rate": f"{success_rate:.1f}%"
        },
        "system_health": "optimal" if success_rate > 95 else "warning" if success_rate > 90 else "critical"
    }

@app.get("/api/conversation/{phone}")
async def get_conversation(phone: str):
    """Obtém contexto de uma conversa"""
    context = SmartConversationContext.load_from_database(phone)
    
    return {
        "phone": phone,
        "collected_info": context.collected_info,
        "conversation_history": context.conversation_history[-5:],  # Últimas 5
        "urgency_level": context.urgency_level,
        "booking_stage": context.booking_stage,
        "missing_info": context.get_missing_required_info()
    }

@app.post("/api/test/message")
async def test_message(phone: str, message: str):
    """Endpoint para testar processamento"""
    result = await process_message_v6(phone, message)
    return result

@app.delete("/api/conversation/{phone}")
async def reset_conversation(phone: str):
    """Reseta conversa"""
    conn = sqlite3.connect('data/fernanda.db')
    cursor = conn.cursor()
    cursor.execute("DELETE FROM smart_contexts WHERE phone = ?", (phone,))
    conn.commit()
    conn.close()
    return {"status": "reset", "phone": phone}

# === INICIALIZAÇÃO ===
@app.on_event("startup")
async def startup_event():
    """Inicialização do sistema"""
    logger.info("🚀 Fernanda IA v6.0 iniciando...")
    logger.info(f"✅ Gemini API: {'Configurada' if GOOGLE_API_KEY else '❌ FALTANDO'}")
    logger.info(f"✅ WhatsApp: {'Configurado' if EVOLUTION_API_KEY else '⚠️ Não configurado'}")
    logger.info(f"✅ Calendar: {'Configurado' if calendar_manager.service else '⚠️ Não configurado'}")
    logger.info(f"✅ Modo: {RUN_MODE}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)