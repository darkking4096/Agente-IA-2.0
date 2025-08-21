"""
core/memory.py - Sistema de Memória Inteligente v6.0
"""

import json
import sqlite3
import re
from datetime import datetime
from typing import Dict, List, Optional, Any


class SmartConversationContext:
    """Contexto inteligente de conversa que persiste no banco"""
    
    def __init__(self, phone: str):
        self.phone = phone
        self.session_id = f"{phone}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.collected_info = {}
        self.conversation_history = []
        self.last_intent = None
        self.urgency_level = 0
        self.booking_stage = "initial"
        self.created_at = datetime.now()
        self.updated_at = datetime.now()
        
    def add_interaction(self, user_msg: str, bot_response: str, extracted_info: Dict = None):
        """Adiciona uma interação à conversa"""
        interaction = {
            "timestamp": datetime.now().isoformat(),
            "user_message": user_msg[:500],  # Limitar tamanho
            "bot_response": bot_response[:500],
            "extracted_info": extracted_info or {},
            "booking_stage": self.booking_stage
        }
        
        self.conversation_history.append(interaction)
        
        # Manter apenas últimas 10 interações em memória
        if len(self.conversation_history) > 10:
            self.conversation_history = self.conversation_history[-10:]
        
        # Atualizar informações coletadas
        if extracted_info:
            for key, value in extracted_info.items():
                if value:  # Só atualizar se valor não vazio
                    self.collected_info[key] = value
        
        self.updated_at = datetime.now()
    
    def get_missing_required_info(self) -> List[str]:
        """Identifica informações obrigatórias que ainda faltam"""
        required_fields = ["name"]
        
        # Para urgências, só nome é obrigatório
        if self.urgency_level >= 7:
            required_fields = ["name"]
        else:
            required_fields = ["name", "service"]
        
        missing = []
        for field in required_fields:
            if not self.collected_info.get(field):
                missing.append(field)
        
        return missing
    
    def is_ready_for_booking(self) -> bool:
        """Verifica se tem informações suficientes para agendar"""
        return len(self.get_missing_required_info()) == 0
    
    def get_conversation_summary(self) -> str:
        """Resumo da conversa para contexto da IA"""
        if not self.conversation_history:
            return "Primeira interação"
        
        # Últimas 3 interações
        recent = self.conversation_history[-3:]
        summary = ""
        
        for interaction in recent:
            summary += f"Cliente: {interaction['user_message'][:100]}\n"
            summary += f"Fernanda: {interaction['bot_response'][:100]}\n"
        
        return summary.strip()
    
    def save_to_database(self):
        """Salva contexto no banco de dados"""
        conn = sqlite3.connect('data/fernanda.db')
        cursor = conn.cursor()
        
        # Criar tabela se não existir
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS smart_contexts (
                phone TEXT PRIMARY KEY,
                session_id TEXT,
                collected_info TEXT,
                conversation_history TEXT,
                last_intent TEXT,
                urgency_level INTEGER,
                booking_stage TEXT,
                created_at TIMESTAMP,
                updated_at TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            INSERT OR REPLACE INTO smart_contexts 
            (phone, session_id, collected_info, conversation_history, 
             last_intent, urgency_level, booking_stage, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            self.phone,
            self.session_id,
            json.dumps(self.collected_info, ensure_ascii=False),
            json.dumps(self.conversation_history, ensure_ascii=False),
            self.last_intent,
            self.urgency_level,
            self.booking_stage,
            self.created_at.isoformat(),
            self.updated_at.isoformat()
        ))
        
        conn.commit()
        conn.close()
    
    @classmethod
    def load_from_database(cls, phone: str):
        """Carrega contexto do banco de dados"""
        conn = sqlite3.connect('data/fernanda.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT session_id, collected_info, conversation_history,
                   last_intent, urgency_level, booking_stage, created_at, updated_at
            FROM smart_contexts WHERE phone = ?
        ''', (phone,))
        
        result = cursor.fetchone()
        conn.close()
        
        if result:
            context = cls(phone)
            context.session_id = result[0]
            context.collected_info = json.loads(result[1] or '{}')
            context.conversation_history = json.loads(result[2] or '[]')
            context.last_intent = result[3]
            context.urgency_level = result[4] or 0
            context.booking_stage = result[5] or "initial"
            
            if result[6]:
                context.created_at = datetime.fromisoformat(result[6])
            if result[7]:
                context.updated_at = datetime.fromisoformat(result[7])
            
            return context
        
        return cls(phone)


class IntelligentInfoExtractor:
    """Extrator inteligente que entende linguagem natural brasileira"""
    
    @staticmethod
    def extract_all_info(message: str, context: SmartConversationContext) -> Dict[str, Any]:
        """Extrai todas as informações possíveis de uma mensagem"""
        extracted = {}
        msg_lower = message.lower().strip()
        
        # 1. NOME (detecção avançada)
        if not context.collected_info.get('name'):
            name_patterns = [
                r'(?:meu nome é|me chamo|sou o?a?|eu sou)\s+([A-ZÀÁÂÃÄÇÉÊËÍÏÓÔÕÖÚÛÜÝ][a-zàáâãäçéêëíïóôõöúûüý]+(?:\s+[A-ZÀÁÂÃÄÇÉÊËÍÏÓÔÕÖÚÛÜÝ][a-zàáâãäçéêëíïóôõöúûüý]+)*)',
                r'^([A-ZÀÁÂÃÄÇÉÊËÍÏÓÔÕÖÚÛÜÝ][a-zàáâãäçéêëíïóôõöúûüý]+(?:\s+[A-ZÀÁÂÃÄÇÉÊËÍÏÓÔÕÖÚÛÜÝ][a-zàáâãäçéêëíïóôõöúûüý]+){1,3})[,.\s]',
                r'(\b[A-ZÀÁÂÃÄÇÉÊËÍÏÓÔÕÖÚÛÜÝ][a-zàáâãäçéêëíïóôõöúûüý]+\s+[A-ZÀÁÂÃÄÇÉÊËÍÏÓÔÕÖÚÛÜÝ][a-zàáâãäçéêëíïóôõöúûüý]+)'
            ]
            
            for pattern in name_patterns:
                match = re.search(pattern, message)
                if match:
                    potential_name = match.group(1).strip()
                    # Validar que não é palavra comum
                    common_words = ['muito', 'pouco', 'hoje', 'amanha', 'semana', 'obrigado', 'valeu']
                    if potential_name.lower() not in common_words and len(potential_name.split()) <= 4:
                        extracted['name'] = potential_name
                        break
        
        # 2. URGÊNCIA (detecção de intensidade)
        urgency_indicators = {
            10: ['insuportável', 'não aguento mais', 'desesperado', 'emergência urgente'],
            9: ['muito forte', 'intenso', 'terrível', 'horrível', 'insuportavel'],
            8: ['forte', 'intensa', 'muita dor', 'bastante dor', 'doendo muito'],
            7: ['dor', 'doendo', 'machucando', 'incomoda muito', 'latejando'],
            6: ['incômodo', 'incomodando', 'sensível', 'desconforto'],
            4: ['leve', 'pouco', 'às vezes', 'eventual', 'de vez em quando'],
            2: ['preventivo', 'check up', 'revisão', 'rotina']
        }
        
        for level, indicators in urgency_indicators.items():
            if any(indicator in msg_lower for indicator in indicators):
                extracted['urgency_level'] = level
                context.urgency_level = max(context.urgency_level, level)
                break
        
        # 3. SERVIÇO/ESPECIALIDADE
        service_mapping = {
            'Endodontia': [
                'dor', 'canal', 'inflamação', 'sensibilidade', 'pulpite', 
                'necrose', 'abscesso', 'dor de dente', 'latejando'
            ],
            'Cirurgia Bucomaxilofacial': [
                'siso', 'extrair', 'tirar dente', 'cirurgia', 'terceiro molar',
                'extração', 'remover', 'arrancar', 'quebrado'
            ],
            'Ortodontia': [
                'aparelho', 'dentes tortos', 'alinhamento', 'ortodôntico',
                'alinhador', 'mordida', 'dentes desalinhados'
            ],
            'Clínica Geral': [
                'limpeza', 'consulta', 'check-up', 'revisão', 'profilaxia',
                'avaliação', 'examinar', 'verificar'
            ],
            'Estética': [
                'clareamento', 'branco', 'estética', 'lente', 'faceta',
                'branqueamento', 'clarear', 'estético'
            ],
            'Implantodontia': [
                'implante', 'prótese', 'dente perdido', 'coroa',
                'substituir dente', 'perdeu dente'
            ]
        }
        
        for specialty, keywords in service_mapping.items():
            if any(keyword in msg_lower for keyword in keywords):
                extracted['service'] = specialty
                break
        
        # 4. INTENÇÃO
        intent_keywords = {
            'agendar': [
                'agendar', 'marcar', 'agendamento', 'consulta', 'horario',
                'quando', 'disponibilidade', 'vaga', 'quero marcar'
            ],
            'cancelar': ['cancelar', 'desmarcar', 'remarcar', 'mudar'],
            'informacao': ['quanto custa', 'preço', 'valor', 'informação', 'quanto é'],
            'urgencia': ['urgência', 'emergência', 'agora', 'hoje', 'imediato']
        }
        
        for intent, keywords in intent_keywords.items():
            if any(keyword in msg_lower for keyword in keywords):
                extracted['intent'] = intent
                context.last_intent = intent
                break
        
        # 5. CONFIRMAÇÃO
        confirmation_words = {
            'sim': ['sim', 'confirmo', 'pode ser', 'perfeito', 'ok', 'beleza', 'fechado', 'top', 'certo'],
            'nao': ['não', 'nao', 'negativo', 'não pode', 'não consigo', 'outro horário']
        }
        
        for response_type, words in confirmation_words.items():
            if any(word in msg_lower for word in words):
                extracted['confirmation'] = response_type
                break
        
        return extracted


class SmartConversationFlow:
    """Gerencia o fluxo da conversa de forma inteligente e natural"""
    
    @staticmethod
    def determine_next_action(context: SmartConversationContext, extracted_info: Dict) -> str:
        """Determina a próxima ação baseada no contexto completo"""
        
        # FAST-TRACK PARA URGÊNCIAS
        if context.urgency_level >= 8:
            if not context.collected_info.get('name'):
                return "collect_name_urgent"
            else:
                return "offer_emergency_slot"
        
        # PRIMEIRA INTERAÇÃO
        if len(context.conversation_history) == 0:
            return "initial_greeting"
        
        # INTENÇÃO EXPLÍCITA DE AGENDAMENTO
        if extracted_info.get('intent') == 'agendar' or extracted_info.get('confirmation') == 'sim':
            missing = context.get_missing_required_info()
            
            if not missing:
                return "suggest_available_times"
            elif 'name' in missing:
                return "collect_name"
            elif 'service' in missing:
                return "collect_service"
        
        # FLUXO BASEADO NO QUE FALTA
        missing = context.get_missing_required_info()
        
        if 'name' in missing:
            return "collect_name"
        elif 'service' in missing and context.urgency_level < 7:
            return "collect_service"
        elif not context.collected_info.get('preferred_time'):
            return "suggest_available_times"
        else:
            return "confirm_booking"
    
    @staticmethod
    def update_booking_stage(context: SmartConversationContext, action: str):
        """Atualiza o estágio do agendamento"""
        stage_mapping = {
            "initial_greeting": "greeting",
            "collect_name": "collecting_info",
            "collect_name_urgent": "collecting_info",
            "collect_service": "collecting_info",
            "suggest_available_times": "scheduling",
            "offer_emergency_slot": "scheduling",
            "confirm_booking": "confirming",
            "booking_confirmed": "completed"
        }
        
        context.booking_stage = stage_mapping.get(action, context.booking_stage)