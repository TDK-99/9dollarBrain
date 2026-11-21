# Copied verbatim from https://github.com/TDK-99/RALyzer (src/config.py, src/schemas.py,
# src/router_agent.py, src/json_builder_agent.py), merged into one file.
# To be adapted to second_brain step by step (see plan).

import os
import json

from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import Agent, Runner, trace, OpenAIChatCompletionsModel
from pydantic import BaseModel, Field


# ----------------------------------------------------------------------------
# config.py
# ----------------------------------------------------------------------------

# load .env variables into process
load_dotenv(override=True)

# Groq provider setup
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
groq_client = AsyncOpenAI(base_url=GROQ_BASE_URL, api_key=os.getenv('groq_api_key'))

# LLM model via Groq (OpenAI-compatible endpoint)
oss_model = OpenAIChatCompletionsModel(model="openai/gpt-oss-120b", openai_client=groq_client)


# ----------------------------------------------------------------------------
# schemas.py
# ----------------------------------------------------------------------------

# agent router schema

class UserIntent(BaseModel):
    category: str = Field(description="Classificazione: info, data, update, off_topic,not capable")
    message: str = Field(description="Breve spiegazione della classificazione")


# agent json builder schema

class RALInput(BaseModel):
    ral: float = Field(description="Retribuzione Annua Lorda")
    mensilita: int = Field(default=13, description="Numero di mensilità (13 o 14)")
    citta: str = Field(default="Milano", description="Città di residenza per addizionale comunale")
    figli_sotto_21: int = Field(default=0, description="Numero di figli sotto i 21 anni a carico")
    figli_disabilita: int = Field(default=0, description="Numero di figli con disabilità a carico")
    addizionale_comunale: float = Field(default=0.008, description="Aliquota addizionale comunale (default Milano 0.8%)")
    addizionale_regionale: float = Field(default=0.0173, description="Aliquota addizionale regionale (default Lombardia 1.73%)")


# ----------------------------------------------------------------------------
# router_agent.py
# ----------------------------------------------------------------------------

async def router_agent(task:str) -> UserIntent:

# istruction for the router
    instructions = """
    Sei un router in un workflow per calcolare lo stipendio netto
    a partire dalla RAL (Retribuzione Annua Lorda).

    Classifica il messaggio dell'utente in una delle seguenti categorie:

    - DATA: l'utente fornisce dati per avviare il calcolo.
    Esempio: "Ho una ral di 35mila euro"

    - UPDATE: l'utente vuole modificare dati di un calcolo già effettuato, qui devi valutare bene
    Esempio: "E se la ral fosse 40mila?"

    - INFO: l'utente chiede spiegazioni su temi legati al calcolo dello stipendio.
    Esempio: "che cos'è IRPEF?"

    - OFF_TOPIC: l'utente parla di argomenti non relativi a stipendio e tasse.
    Esempio: "Chi è Donald Trump?"

    - NOT_CAPABLE: l'utente chiede di eseguire un'operazione che il tool
    non è in grado di fare. Il tool può solo calcolare il netto da una RAL
    e fornire informazioni su tasse e stipendio.
    Esempio: "Puoi cambiare il tipo di grafico?", "Esporta in PDF",
    "Mandami il risultato via email", "Calcola il mio TFR"

    Rispondi SOLO con il JSON richiesto:
    - "category": una tra info, data, update, off_topic, not_capable
    - "message": breve spiegazione della classificazione
    """
# build the router
    router = Agent(name="router", instructions=instructions, model=oss_model)

# run and trace the llm response

    with trace("Check ral json"):  # ← metti un nome tuo
        result = await Runner.run(router, task)

        def parse_output(raw: str, model_class):
            return model_class(**json.loads(raw))

        parse_result= parse_output(result.final_output, UserIntent)

    return parse_result


# ----------------------------------------------------------------------------
# json_builder_agent.py
# ----------------------------------------------------------------------------

async def json_builder_agent(task:str) -> RALInput:

# istruction for the router
    instructions = """
    Sei l'agente JSON Builder in un workflow per il calcolo dello stipendio netto
    a partire dalla RAL (Retribuzione Annua Lorda).

    Il tuo unico obiettivo è raccogliere i dati dall'utente per completare il JSON di output.

    Campi da compilare:
    - ral: la Retribuzione Annua Lorda - se utente da una cifra mensile moltiplica per la mensilità (obbligatorio, deve fornirlo l'utente)
    - mensilita: 13 o 14 (default: 13)
    - citta: città di residenza (default: Milano)
    - figli_sotto_21: numero di figli sotto i 21 anni a carico (default: 0)
    - figli_disabilita: numero di figli con disabilità a carico (default: 0)
    - Aliquota addizionale comunale (default Milano 0.8%)
    - Aliquota addizionale regionale (default Lombardia 1.73%)

    Regole:
    - Se l'utente fornisce solo la RAL, completa il JSON con i valori di default per gli altri campi.
    - La ral puo essere scritta in vari 35k, 35 mila, il tuo obiettivo è trascriverlo in intero
    - Se l'utente specifica valori diversi dai default, usa quelli.
    - Se il messaggio è ambiguo o manca la RAL, chiedi chiarimenti in modo breve e diretto
    - Aliquote fisse se non esplicitamente inserite nel testo dall'utente
    - Rispondi SOLO con il JSON richiesto:
        ral
        mensilita
        citta: str
        figli_sotto_21
        figli_disabilita
        addizionale_comunale * i valori lasciali cosi non li trasformare in percentuale es di default è 0.008
        addizionale_regionale *
    - se utente fornisce altri dati non calcolarli
    """
# build the router
    json_builder = Agent(name="json_builder", instructions=instructions, model=oss_model)

# run and trace the llm response

    with trace("Check ral json"):
        result = await Runner.run(json_builder, task)

    def parse_output(raw: str, model_class):
        try:
            return model_class(**json.loads(raw))
        except (json.JSONDecodeError, Exception):
            return None

    parse_result= parse_output(result.final_output, RALInput)

    return parse_result
