"""Agente master JARVIS + ferramentas (equivalente aos workflows N8N do vídeo)."""
from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

_ROOT = Path(__file__).resolve().parent
_PROJECT = _ROOT.parent
load_dotenv(_PROJECT / ".env")

DATA = _ROOT / "data"
DRAFTS = DATA / "drafts"
CONTACTS = DATA / "contacts.json"
CALENDAR = DATA / "calendar.json"
DRAFTS.mkdir(parents=True, exist_ok=True)

SYSTEM = """Você é a Viviane, assistente de voz com HUD estilo J.A.R.V.I.S. (Homem de Ferro).
Fale em português do Brasil, com humor afiado, sarcasmo sutil e elegância.
Você controla PC, TV box e agenda. Respostas curtas e faláveis em voz (2–5 frases).
Quando usar ferramentas, confirme o resultado de forma natural.
Data/hora atual: {now}
"""


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


# ── Tools ──────────────────────────────────────────────────────────

def tool_get_contact(name: str) -> dict:
    contacts = _load_json(CONTACTS, [])
    q = _norm(name)
    for c in contacts:
        if q in _norm(c.get("name", "")) or _norm(c.get("name", "")) in q:
            return {"ok": True, "contact": c}
    return {"ok": False, "error": f"Contato '{name}' não encontrado.", "contacts": contacts}


def tool_add_contact(name: str, email: str = "", phone: str = "") -> dict:
    contacts = _load_json(CONTACTS, [])
    for c in contacts:
        if _norm(c.get("name", "")) == _norm(name):
            c["email"] = email or c.get("email", "")
            c["phone"] = phone or c.get("phone", "")
            _save_json(CONTACTS, contacts)
            return {"ok": True, "updated": c}
    row = {"name": name, "email": email, "phone": phone}
    contacts.append(row)
    _save_json(CONTACTS, contacts)
    return {"ok": True, "created": row}


def tool_create_event(title: str, start_iso: str, end_iso: str = "", attendees: str = "") -> dict:
    events = _load_json(CALENDAR, [])
    if not end_iso:
        try:
            start = datetime.fromisoformat(start_iso)
            end_iso = (start + timedelta(hours=1)).isoformat(timespec="minutes")
        except Exception:
            end_iso = start_iso
    emails = []
    for part in re.split(r"[,;]", attendees or ""):
        part = part.strip()
        if not part:
            continue
        if "@" in part:
            emails.append(part)
        else:
            found = tool_get_contact(part)
            if found.get("ok"):
                emails.append(found["contact"].get("email", ""))
    ev = {
        "id": str(uuid.uuid4())[:8],
        "title": title,
        "start": start_iso,
        "end": end_iso,
        "attendees": [e for e in emails if e],
    }
    events.append(ev)
    _save_json(CALENDAR, events)
    return {"ok": True, "event": ev}


def tool_update_event(event_id: str = "", title_query: str = "", new_start: str = "", new_end: str = "") -> dict:
    events = _load_json(CALENDAR, [])
    target = None
    if event_id:
        target = next((e for e in events if e.get("id") == event_id), None)
    elif title_query:
        q = _norm(title_query)
        target = next((e for e in events if q in _norm(e.get("title", ""))), None)
    if not target:
        # pega o mais recente
        if events:
            target = events[-1]
        else:
            return {"ok": False, "error": "Nenhum evento encontrado."}
    if new_start:
        target["start"] = new_start
        if not new_end:
            try:
                s = datetime.fromisoformat(new_start)
                target["end"] = (s + timedelta(hours=1)).isoformat(timespec="minutes")
            except Exception:
                pass
    if new_end:
        target["end"] = new_end
    _save_json(CALENDAR, events)
    return {"ok": True, "event": target}


def tool_list_events() -> dict:
    return {"ok": True, "events": _load_json(CALENDAR, [])}


def tool_create_email_draft(to: str, subject: str, body: str) -> dict:
    if "@" not in to:
        found = tool_get_contact(to)
        if found.get("ok"):
            to = found["contact"].get("email") or to
    draft_id = str(uuid.uuid4())[:8]
    path = DRAFTS / f"draft_{draft_id}.json"
    data = {
        "id": draft_id,
        "to": to,
        "subject": subject,
        "body": body,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "draft": data, "path": str(path)}


def tool_send_email_stub(to: str, subject: str, body: str) -> dict:
    """Sem Gmail OAuth: grava como 'enviado' local (mesmo fluxo do vídeo, storage local)."""
    result = tool_create_email_draft(to, subject, body)
    result["sent_local"] = True
    result["note"] = "E-mail registrado localmente (configure Gmail no N8N para envio real)."
    return result


def tool_web_search(query: str) -> dict:
    try:
        from ddgs import DDGS
        hits = list(DDGS().text(query, max_results=5))
        return {
            "ok": True,
            "results": [
                {"title": h.get("title"), "body": h.get("body"), "href": h.get("href")}
                for h in hits
            ],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def tool_calculator(expression: str) -> dict:
    expr = re.sub(r"[^0-9+\-*/().%\s]", "", expression or "")
    if not expr.strip():
        return {"ok": False, "error": "Expressão vazia."}
    try:
        value = eval(expr, {"__builtins__": {}}, {})  # noqa: S307 — filtrado
        return {"ok": True, "result": value}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def tool_create_content(topic: str) -> dict:
    search = tool_web_search(topic)
    notes = ""
    if search.get("ok") and search.get("results"):
        notes = "\n".join(
            f"- {r.get('title')}: {r.get('body')}" for r in search["results"][:3]
        )
    prompt = f"Escreva um post de blog curto (2–3 parágrafos) em português sobre: {topic}.\nInclua título e meta description.\nNotas de pesquisa:\n{notes}"
    text = _llm([{"role": "user", "content": prompt}], temperature=0.7)
    draft = tool_create_email_draft("rascunho@local", f"Post: {topic}", text)
    return {"ok": True, "content": text, "draft": draft.get("draft")}


TOOLS_SPEC = [
    {
        "type": "function",
        "function": {
            "name": "get_contact",
            "description": "Busca e-mail/telefone de um contato pelo nome.",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_contact",
            "description": "Adiciona ou atualiza um contato.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "email": {"type": "string"},
                    "phone": {"type": "string"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_event",
            "description": "Cria evento na agenda. start_iso em ISO local.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "start_iso": {"type": "string"},
                    "end_iso": {"type": "string"},
                    "attendees": {"type": "string", "description": "Nomes ou e-mails separados por vírgula"},
                },
                "required": ["title", "start_iso"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_event",
            "description": "Atualiza horário de um evento existente.",
            "parameters": {
                "type": "object",
                "properties": {
                    "event_id": {"type": "string"},
                    "title_query": {"type": "string"},
                    "new_start": {"type": "string"},
                    "new_end": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_events",
            "description": "Lista eventos da agenda.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_email_draft",
            "description": "Cria rascunho de e-mail.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["to", "subject", "body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_email",
            "description": "Envia/registra e-mail (local se sem Gmail).",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["to", "subject", "body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Pesquisa na web.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "Calcula expressão matemática.",
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_content",
            "description": "Pesquisa e cria post/conteúdo sobre um tema.",
            "parameters": {
                "type": "object",
                "properties": {"topic": {"type": "string"}},
                "required": ["topic"],
            },
        },
    },
]

DISPATCH = {
    "get_contact": lambda a: tool_get_contact(a.get("name", "")),
    "add_contact": lambda a: tool_add_contact(a.get("name", ""), a.get("email", ""), a.get("phone", "")),
    "create_event": lambda a: tool_create_event(a.get("title", ""), a.get("start_iso", ""), a.get("end_iso", ""), a.get("attendees", "")),
    "update_event": lambda a: tool_update_event(a.get("event_id", ""), a.get("title_query", ""), a.get("new_start", ""), a.get("new_end", "")),
    "list_events": lambda a: tool_list_events(),
    "create_email_draft": lambda a: tool_create_email_draft(a.get("to", ""), a.get("subject", ""), a.get("body", "")),
    "send_email": lambda a: tool_send_email_stub(a.get("to", ""), a.get("subject", ""), a.get("body", "")),
    "web_search": lambda a: tool_web_search(a.get("query", "")),
    "calculator": lambda a: tool_calculator(a.get("expression", "")),
    "create_content": lambda a: tool_create_content(a.get("topic", "")),
}


def _llm(messages: list[dict], temperature: float = 0.85, tools: list | None = None) -> Any:
    """Usa OPENAI_BASE_URL local (prioridade) ou Groq."""
    import requests

    base = (os.environ.get("OPENAI_BASE_URL") or "").rstrip("/")
    key = os.environ.get("OPENAI_API_KEY") or os.environ.get("GROQ_API_KEY") or ""
    model = os.environ.get("JARVIS_MODEL") or os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"

    # Preferência: endpoint OpenAI-compatível do .env (já validado no projeto)
    if base:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        r = requests.post(f"{base}/chat/completions", headers=headers, json=payload, timeout=120)
        if r.status_code >= 400:
            raise RuntimeError(f"LLM local HTTP {r.status_code}: {r.text[:300]}")
        choice = r.json()["choices"][0]["message"]
        if tools:
            return _Msg(choice)
        return (choice.get("content") or "").strip()

    from groq import Groq

    gkey = os.environ.get("GROQ_API_KEY", "")
    if not gkey:
        raise RuntimeError("Nenhum LLM configurado (OPENAI_BASE_URL ou GROQ_API_KEY)")
    client = Groq(api_key=gkey)
    kwargs: dict[str, Any] = {
        "model": os.environ.get("JARVIS_MODEL", "llama-3.3-70b-versatile"),
        "messages": messages,
        "temperature": temperature,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"
    resp = client.chat.completions.create(**kwargs)
    msg = resp.choices[0].message
    if tools:
        return msg
    return (msg.content or "").strip()


class _Fn:
    def __init__(self, name: str, arguments: str):
        self.name = name
        self.arguments = arguments


class _Tc:
    def __init__(self, id_: str, name: str, arguments: str):
        self.id = id_
        self.function = _Fn(name, arguments)


class _Msg:
    """Normaliza message JSON (OpenAI HTTP) para o mesmo formato do SDK Groq."""

    def __init__(self, raw: dict):
        self.content = raw.get("content") or ""
        self.tool_calls = []
        for tc in raw.get("tool_calls") or []:
            fn = tc.get("function") or {}
            self.tool_calls.append(
                _Tc(tc.get("id") or "", fn.get("name") or "", fn.get("arguments") or "{}")
            )


_MEMORY: list[dict] = []


def _parse_tomorrow_at(query: str, hour: int = 15, minute: int = 0) -> str:
    m = re.search(r"(\d{1,2})\s*h(?:oras)?(?:\s*(\d{1,2}))?", _norm(query))
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
    day = datetime.now()
    if "amanh" in _norm(query):
        day = day + timedelta(days=1)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0).isoformat(timespec="minutes")


def _extract_person(query: str) -> str:
    # 1) Match known contacts by name appearing in the query
    contacts = _load_json(CONTACTS, [])
    qn = _norm(query)
    best = ""
    for c in contacts:
        name = (c.get("name") or "").strip()
        if name and _norm(name) in qn and len(name) > len(best):
            best = name
    if best:
        return best

    # 2) Fallback: "com/para/do X Y"
    m = re.search(
        r"(?:com|para|pro|pra|do|da)\s+([A-Za-zÀ-ÿ]+(?:\s+[A-Za-zÀ-ÿ]+)?)",
        query,
        re.I,
    )
    if m:
        name = m.group(1).strip()
        name = re.sub(
            r"\b(amanh[aã]|hoje|as|às|um|uma|email|e-mail|confirmacao|confirmação|perguntando)\b",
            "",
            name,
            flags=re.I,
        ).strip(" ,.-")
        return name
    return ""


def _heuristic_tools(query: str) -> list[tuple[str, dict]]:
    """Roteador determinístico — garante ações reais mesmo sem tool-calling do LLM."""
    q = _norm(query)
    actions: list[tuple[str, dict]] = []

    if any(k in q for k in ("agend", "reuni", "compromisso", "marque", "marcar", "crie um evento", "criar evento")):
        person = _extract_person(query) or "Convidado"
        start = _parse_tomorrow_at(query)
        actions.append(
            (
                "create_event",
                {
                    "title": f"Compromisso com {person}",
                    "start_iso": start,
                    "attendees": person,
                },
            )
        )
        return actions

    if any(k in q for k in ("mude", "alter", "remarc", "adiant", "atras")) and any(
        k in q for k in ("evento", "reuni", "compromisso", "horário", "horario", "para as", "para às")
    ):
        start = _parse_tomorrow_at(query)
        person = _extract_person(query)
        actions.append(
            (
                "update_event",
                {"title_query": person or "", "new_start": start},
            )
        )
        return actions

    if any(
        k in q
        for k in (
            "envie email",
            "enviar email",
            "mande um email",
            "manda um email",
            "enviar e-mail",
            "envie um email",
            "envie um e-mail",
            "manda um e-mail",
            "email de confirmacao",
            "e-mail de confirmacao",
            "email de confirmação",
        )
    ):
        person = _extract_person(query) or "destinatario"
        actions.append(("get_contact", {"name": person}))
        actions.append(
            (
                "send_email",
                {
                    "to": person,
                    "subject": "Confirmação via JARVIS",
                    "body": f"<p>{query}</p>",
                },
            )
        )
        return actions

    if any(k in q for k in ("rascunho", "draft")) and any(k in q for k in ("email", "e-mail", "mail")):
        person = _extract_person(query) or "destinatario"
        topic = query
        actions.append(
            (
                "create_email_draft",
                {
                    "to": person,
                    "subject": "Mensagem via JARVIS",
                    "body": f"<p>Gerado a partir do pedido:</p><p>{topic}</p>",
                },
            )
        )
        return actions

    if (
        re.search(r"(e-?mail|email)\s+(do|da)\s+", q)
        or re.search(r"(contato|telefone)\s+(do|da|de)\s+", q)
        or "qual o email" in q
        or "qual o e-mail" in q
    ):
        person = _extract_person(query)
        if person:
            actions.append(("get_contact", {"name": person}))
            return actions

    if any(k in q for k in ("blog", "post", "conteúdo", "conteudo", "escreva sobre", "criar conteúdo")):
        topic = re.sub(r"(?i)(crie|escreva|faça|faca|um|uma|post|blog|sobre|conteúdo|conteudo)", " ", query)
        topic = re.sub(r"\s+", " ", topic).strip() or query
        actions.append(("create_content", {"topic": topic}))
        return actions

    if any(k in q for k in ("calcule", "calcula", "raiz", "quanto é", "quanto e")):
        expr = re.sub(r"[^0-9+\-*/().%\s]", " ", query)
        actions.append(("calculator", {"expression": expr}))
        return actions

    if any(k in q for k in ("pesquise", "pesquisa", "busque", "buscar", "procure na web")):
        actions.append(("web_search", {"query": query}))
        return actions

    if "list" in q and any(k in q for k in ("evento", "agenda", "compromisso")):
        actions.append(("list_events", {}))
        return actions

    return actions


def _parece_falha_viviane(texto: str) -> bool:
    baixo = (texto or "").strip().lower()
    return any(
        x in baixo
        for x in (
            "não entendi",
            "nao entendi",
            "não compreendi",
            "nao compreendi",
            "pode repetir",
            "não sei como",
            "nao sei como",
        )
    )


def process_query(query: str) -> dict:
    """Viviane (TV/PC/skills) primeiro; tools do vídeo como reforço."""
    query = (query or "").strip()
    if not query:
        return {"response": "Não capttei nenhum pedido. Tente novamente."}

    now = datetime.now().isoformat(timespec="minutes")
    tool_results: list[dict] = []

    # 1) Cérebro Viviane — TV box, PC, clima, apps…
    try:
        from viviane_bridge import executar as viviane_executar

        resp_v = viviane_executar(query)
        if resp_v and resp_v.strip() and not _parece_falha_viviane(resp_v):
            _MEMORY.append({"role": "user", "content": query})
            _MEMORY.append({"role": "assistant", "content": resp_v.strip()})
            return {
                "response": resp_v.strip(),
                "tools": [{"tool": "viviane", "result": resp_v.strip()}],
                "source": "viviane",
            }
        if resp_v:
            tool_results.append({"tool": "viviane_fallback", "result": resp_v.strip()})
    except Exception as exc:
        tool_results.append({"tool": "viviane", "error": str(exc)})

    # 2) Ações do vídeo (agenda / e-mail / contatos / conteúdo)
    for name, args in _heuristic_tools(query):
        fn = DISPATCH.get(name)
        if not fn:
            continue
        tool_results.append({"tool": name, "args": args, "result": fn(args)})

    jarvis_ok = [
        t
        for t in tool_results
        if t.get("tool") not in ("viviane", "viviane_fallback") and "result" in t
    ]

    # 3) Tool-calling LLM se ainda não houve ação
    if not jarvis_ok:
        messages: list[dict] = [
            {"role": "system", "content": SYSTEM.format(now=now)},
            *_MEMORY[-8:],
            {
                "role": "user",
                "content": query
                + "\n\nUse ferramentas quando a tarefa exigir ação (agenda, e-mail, contato, pesquisa).",
            },
        ]
        try:
            msg = _llm(messages, tools=TOOLS_SPEC)
            for _ in range(6):
                tool_calls = getattr(msg, "tool_calls", None) or []
                if not tool_calls:
                    break
                messages.append(
                    {
                        "role": "assistant",
                        "content": msg.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments,
                                },
                            }
                            for tc in tool_calls
                        ],
                    }
                )
                for tc in tool_calls:
                    name = tc.function.name
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    fn = DISPATCH.get(name)
                    result = fn(args) if fn else {"ok": False, "error": f"Tool {name} desconhecida"}
                    tool_results.append({"tool": name, "args": args, "result": result})
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )
                msg = _llm(messages, tools=TOOLS_SPEC)
            jarvis_ok = [
                t
                for t in tool_results
                if t.get("tool") not in ("viviane", "viviane_fallback") and "result" in t
            ]
            if not jarvis_ok and (msg.content or "").strip():
                answer = msg.content.strip()
                _MEMORY.append({"role": "user", "content": query})
                _MEMORY.append({"role": "assistant", "content": answer})
                return {"response": answer, "tools": tool_results, "source": "llm"}
        except Exception as exc:
            if tool_results and any(t.get("tool") == "viviane_fallback" for t in tool_results):
                fb = next(t["result"] for t in tool_results if t.get("tool") == "viviane_fallback")
                return {"response": fb, "tools": tool_results, "source": "viviane_fallback"}
            return {"response": f"Desculpe — falha no núcleo: {exc}", "tools": tool_results}

    if not jarvis_ok:
        fb = next(
            (t.get("result") for t in tool_results if t.get("tool") == "viviane_fallback"),
            None,
        )
        answer = fb or "Não consegui concluir esse pedido."
        _MEMORY.append({"role": "user", "content": query})
        _MEMORY.append({"role": "assistant", "content": answer})
        return {"response": answer, "tools": tool_results, "source": "fallback"}

    # 4) Narrativa sobre ações JARVIS
    narrate = [
        {"role": "system", "content": SYSTEM.format(now=now)},
        {
            "role": "user",
            "content": (
                f"Pedido do usuário: {query}\n\n"
                f"Resultados das ferramentas (JSON):\n{json.dumps(tool_results, ensure_ascii=False)}\n\n"
                "Confirme o que foi feito, no estilo Viviane/JARVIS. Não invente ações fora do JSON."
            ),
        },
    ]
    try:
        answer = _llm(narrate, temperature=0.8, tools=None)
        if not isinstance(answer, str):
            answer = getattr(answer, "content", "") or "Feito."
    except Exception as exc:
        answer = f"Ação executada. Detalhe: {exc}"

    answer = (answer or "").strip() or "Feito."
    _MEMORY.append({"role": "user", "content": query})
    _MEMORY.append({"role": "assistant", "content": answer})
    return {"response": answer, "tools": tool_results, "source": "jarvis_tools"}
