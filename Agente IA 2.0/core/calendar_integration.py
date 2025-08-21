"""
core/calendar_integration.py - Cliente Google Calendar v6.0
"""

import os
import json
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
import logging

try:
    from google.oauth2.service_account import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    import pytz
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False

logger = logging.getLogger(__name__)


class GoogleCalendarManager:
    """Gerenciador completo do Google Calendar para agendamentos"""
    
    def __init__(self):
        self.credentials_path = os.getenv("GOOGLE_CREDENTIALS_PATH", "credentials.json")
        self.timezone = pytz.timezone('America/Sao_Paulo')
        self.calendar_ids = self._load_calendar_config()
        self.service = self._authenticate()
        
        # Horários de funcionamento
        self.business_hours = {
            'monday': {'start': '08:00', 'end': '18:00'},
            'tuesday': {'start': '08:00', 'end': '18:00'},
            'wednesday': {'start': '08:00', 'end': '18:00'},
            'thursday': {'start': '08:00', 'end': '18:00'},
            'friday': {'start': '08:00', 'end': '18:00'},
            'saturday': {'start': '08:00', 'end': '12:00'},
            'sunday': {'closed': True}
        }
    
    def _load_calendar_config(self) -> Dict[str, str]:
        """Carrega IDs dos calendários de cada especialidade"""
        try:
            with open('clinica_config.json', 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config.get('google_calendar', {}).get('calendars', {})
        except:
            # Calendários padrão
            return {
                "Clínica Geral": "primary",
                "Endodontia": "primary",
                "Ortodontia": "primary",
                "Cirurgia": "primary",
                "Estética": "primary"
            }
    
    def _authenticate(self):
        """Autentica com Google Calendar API"""
        if not GOOGLE_AVAILABLE:
            logger.warning("Google Calendar libraries não instaladas")
            return None
            
        try:
            if not os.path.exists(self.credentials_path):
                logger.warning(f"Arquivo {self.credentials_path} não encontrado")
                return None
                
            credentials = Credentials.from_service_account_file(
                self.credentials_path,
                scopes=['https://www.googleapis.com/auth/calendar']
            )
            return build('calendar', 'v3', credentials=credentials)
        except Exception as e:
            logger.error(f"❌ Erro na autenticação Google Calendar: {e}")
            return None
    
    async def get_available_slots(
        self, 
        specialty: str, 
        date: datetime, 
        duration_minutes: int = 60
    ) -> List[Dict[str, str]]:
        """Obtém horários disponíveis para uma especialidade em uma data"""
        
        if not self.service:
            # Fallback: horários fixos simulados
            return self._get_simulated_slots(date)
        
        calendar_id = self.calendar_ids.get(specialty, "primary")
        
        # Horário de funcionamento do dia
        weekday = date.strftime('%A').lower()
        if weekday not in self.business_hours or self.business_hours[weekday].get('closed'):
            return []
        
        start_time = self.business_hours[weekday]['start']
        end_time = self.business_hours[weekday]['end']
        
        # Converter para datetime
        start_hour, start_min = map(int, start_time.split(':'))
        end_hour, end_min = map(int, end_time.split(':'))
        
        day_start = date.replace(hour=start_hour, minute=start_min, second=0, microsecond=0)
        day_end = date.replace(hour=end_hour, minute=end_min, second=0, microsecond=0)
        
        try:
            # Buscar eventos do dia
            events = await self._get_events_for_day(calendar_id, date)
            
            # Gerar slots disponíveis
            available_slots = []
            current_time = day_start
            
            while current_time + timedelta(minutes=duration_minutes) <= day_end:
                slot_end = current_time + timedelta(minutes=duration_minutes)
                
                # Verificar se slot está livre
                is_free = True
                for event in events:
                    event_start = self._parse_datetime(event['start'])
                    event_end = self._parse_datetime(event['end'])
                    
                    # Verificar sobreposição
                    if (current_time < event_end and slot_end > event_start):
                        is_free = False
                        break
                
                if is_free:
                    available_slots.append({
                        'start_time': current_time.strftime('%H:%M'),
                        'end_time': slot_end.strftime('%H:%M'),
                        'datetime': current_time.isoformat(),
                        'display': f"{current_time.strftime('%H:%M')}"
                    })
                
                # Próximo slot (intervalos de 30 minutos)
                current_time += timedelta(minutes=30)
            
            return available_slots[:5]  # Máximo 5 sugestões
            
        except Exception as e:
            logger.error(f"Erro ao buscar slots: {e}")
            return self._get_simulated_slots(date)
    
    def _get_simulated_slots(self, date: datetime) -> List[Dict[str, str]]:
        """Fallback: slots simulados quando Calendar não está disponível"""
        weekday = date.strftime('%A').lower()
        
        if weekday == 'sunday' or weekday not in self.business_hours:
            return []
        
        # Horários padrão simulados
        base_slots = ["09:00", "10:00", "11:00", "14:00", "15:00", "16:00", "17:00"]
        
        if weekday == 'saturday':
            base_slots = ["09:00", "10:00", "11:00"]
        
        # Simular alguns ocupados
        import random
        available_count = random.randint(3, 5)
        available_slots = random.sample(base_slots, min(available_count, len(base_slots)))
        
        return [
            {
                'start_time': slot,
                'end_time': f"{int(slot.split(':')[0]) + 1}:00",
                'datetime': date.replace(
                    hour=int(slot.split(':')[0]), 
                    minute=int(slot.split(':')[1])
                ).isoformat(),
                'display': slot
            }
            for slot in sorted(available_slots)
        ]
    
    async def _get_events_for_day(self, calendar_id: str, date: datetime) -> List[Dict]:
        """Obtém eventos de um calendário para um dia específico"""
        try:
            # Início e fim do dia
            start_of_day = date.replace(hour=0, minute=0, second=0, microsecond=0)
            end_of_day = date.replace(hour=23, minute=59, second=59, microsecond=999999)
            
            # Converter para UTC
            start_utc = start_of_day.astimezone(timezone.utc).isoformat()
            end_utc = end_of_day.astimezone(timezone.utc).isoformat()
            
            # Buscar eventos
            events_result = self.service.events().list(
                calendarId=calendar_id,
                timeMin=start_utc,
                timeMax=end_utc,
                singleEvents=True,
                orderBy='startTime'
            ).execute()
            
            return events_result.get('items', [])
            
        except HttpError as e:
            logger.error(f"❌ Erro ao buscar eventos: {e}")
            return []
    
    def _parse_datetime(self, dt_dict: Dict) -> datetime:
        """Converte datetime do Google Calendar para datetime Python"""
        if 'dateTime' in dt_dict:
            # Evento com horário específico
            dt_str = dt_dict['dateTime']
            dt = datetime.fromisoformat(dt_str.replace('Z', '+00:00'))
            return dt.astimezone(self.timezone)
        else:
            # Evento de dia inteiro
            date_str = dt_dict['date']
            return datetime.strptime(date_str, '%Y-%m-%d').replace(tzinfo=self.timezone)
    
    async def create_appointment(
        self,
        specialty: str,
        patient_name: str,
        patient_phone: str,
        start_datetime: datetime,
        duration_minutes: int = 60,
        notes: str = ""
    ) -> Optional[str]:
        """Cria um agendamento no Google Calendar"""
        
        if not self.service:
            logger.info(f"Agendamento simulado: {patient_name} - {specialty} - {start_datetime}")
            return f"simulated_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        calendar_id = self.calendar_ids.get(specialty, "primary")
        end_datetime = start_datetime + timedelta(minutes=duration_minutes)
        
        event = {
            'summary': f'📋 {patient_name} - {specialty}',
            'description': f"""
Paciente: {patient_name}
Telefone: {patient_phone}
Especialidade: {specialty}
Observações: {notes}

🤖 Agendado via Fernanda IA
            """.strip(),
            'start': {
                'dateTime': start_datetime.isoformat(),
                'timeZone': str(self.timezone),
            },
            'end': {
                'dateTime': end_datetime.isoformat(),
                'timeZone': str(self.timezone),
            },
            'reminders': {
                'useDefault': False,
                'overrides': [
                    {'method': 'popup', 'minutes': 60},  # 1 hora antes
                ],
            },
        }
        
        try:
            result = self.service.events().insert(
                calendarId=calendar_id, 
                body=event
            ).execute()
            
            logger.info(f"✅ Evento criado: {result.get('id')}")
            return result.get('id')
            
        except HttpError as e:
            logger.error(f"❌ Erro ao criar evento: {e}")
            return None
    
    async def suggest_smart_slots(
        self,
        specialty: str,
        urgency_level: int = 0,
        days_ahead: int = 7
    ) -> List[Dict]:
        """Sugere horários inteligentes baseados na urgência"""
        
        suggestions = []
        today = datetime.now(self.timezone)
        
        # Para urgências, começar hoje
        start_date = today if urgency_level >= 8 else today + timedelta(days=1)
        
        for day_offset in range(days_ahead):
            check_date = start_date + timedelta(days=day_offset)
            
            # Pular domingos
            if check_date.strftime('%A').lower() == 'sunday':
                continue
            
            # Obter slots disponíveis
            slots = await self.get_available_slots(specialty, check_date)
            
            # Para urgências, priorizar slots mais próximos
            if urgency_level >= 8 and slots:
                suggestions.extend(slots[:2])  # Primeiros 2 slots do dia
                break  # Para urgência, só o primeiro dia disponível
            
            # Para consultas normais, oferecer algumas opções
            if slots:
                suggestions.extend(slots[:2])  # Primeiros 2 slots do dia
            
            # Limite de sugestões
            if len(suggestions) >= 4:
                break
        
        # Adicionar informações contextuais
        for suggestion in suggestions:
            dt = datetime.fromisoformat(suggestion['datetime'])
            suggestion['date_display'] = self._format_date_portuguese(dt)
            suggestion['urgency_note'] = "⚡ Urgência" if urgency_level >= 8 else ""
        
        return suggestions[:4]  # Máximo 4 sugestões
    
    def _format_date_portuguese(self, dt: datetime) -> str:
        """Formata data em português brasileiro"""
        weekdays = {
            'Monday': 'Segunda', 'Tuesday': 'Terça', 'Wednesday': 'Quarta',
            'Thursday': 'Quinta', 'Friday': 'Sexta', 'Saturday': 'Sábado', 
            'Sunday': 'Domingo'
        }
        
        months = {
            1: 'jan', 2: 'fev', 3: 'mar', 4: 'abr', 5: 'mai', 6: 'jun',
            7: 'jul', 8: 'ago', 9: 'set', 10: 'out', 11: 'nov', 12: 'dez'
        }
        
        weekday = weekdays[dt.strftime('%A')]
        day = dt.day
        month = months[dt.month]
        
        # Se for hoje
        today = datetime.now(self.timezone)
        if dt.date() == today.date():
            return "Hoje"
        elif dt.date() == (today + timedelta(days=1)).date():
            return "Amanhã"
        else:
            return f"{weekday} {day}/{month}"