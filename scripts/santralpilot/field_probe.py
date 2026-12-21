"""Run one native, locally resolved field-reference lookup on the selected Mac adapter."""

import json

from benchmark import http


def probe_reference(url, arm, path):
    catalog = json.loads(path.read_text())
    f = next(x for x in catalog["facts"] if x["id"] == "regime")
    source = next(x for x in catalog["sources"] if x["id"] == f["source"])
    tool = {
        "type": "function",
        "function": {
            "name": "read_c01_reference",
            "description": "Read a cited field observation.",
            "parameters": {
                "type": "object",
                "properties": {"fact_id": {"type": "string"}},
                "required": ["fact_id"],
            },
        },
    }
    messages = [
        {
            "role": "system",
            "content": "Verilen saha referansını araçla aç ve ölçülen değeri kaynağıyla Türkçe bildir.",
        },
        {
            "role": "user",
            "content": "Aynı yükte T4 ölçümünün yağlama rejimine göre nasıl değiştiğini göster. fact_id=regime",
        },
    ]

    def invoke(extra):
        return http(
            url + "/v1/chat/completions",
            {
                "model": arm,
                "temperature": 0,
                "max_tokens": 256,
                "messages": messages,
                "chat_template_kwargs": {"enable_thinking": False},
                **extra,
            },
        )["choices"][0]["message"]

    first = invoke({"tools": [tool]})
    calls = first.get("tool_calls") or []
    result = {
        "fact_id": f["id"],
        "native_call": False,
        "answer": None,
        "cites_source": False,
        "values_correct": False,
    }
    if len(calls) != 1 or calls[0]["function"]["name"] != "read_c01_reference":
        return result
    try:
        args = json.loads(calls[0]["function"]["arguments"])
    except (TypeError, ValueError):
        return result
    if args != {"fact_id": f["id"]}:
        return result
    result["native_call"] = True
    messages.extend(
        [
            first,
            {
                "role": "tool",
                "tool_call_id": calls[0]["id"],
                "content": json.dumps(
                    {
                        "fact": f["tr"],
                        "source": source["id"],
                        "locator": source["locator"],
                        "url": source["url"],
                    },
                    ensure_ascii=False,
                ),
            },
        ]
    )
    answer = invoke({}).get("content") or ""
    result.update(
        answer=answer,
        cites_source=source["id"] in answer or source["url"] in answer,
        values_correct=all(number in answer.replace(",", ".") for number in ("101.7", "85.2")),
    )
    return result
