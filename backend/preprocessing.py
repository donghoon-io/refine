from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import request

from google.genai import types

import genai

GROBID_URL = os.getenv("GROBID_URL", "http://<grobid-host>:<grobid-port>")

DESIGN_CONTEXT_DIMENSIONS = [
    "who",
    "domain",
    "modality",
    "pain_point",
    "client",
    "metric",
]


@dataclass
class PaperArtifacts:
    paper_id: str
    xml_text: str
    design_context: dict[str, str]
    implications: list[dict[str, Any]]
    index_entry: list[Any]


def call_grobid(pdf_path: str | Path, grobid_url: str = GROBID_URL) -> str:
    """
    Convert a paper PDF into TEI XML using a running GROBID service.
    """
    pdf_path = Path(pdf_path)
    with pdf_path.open("rb") as pdf_file:
        pdf_bytes = pdf_file.read()

    grobid_endpoint = f"{grobid_url.rstrip('/')}/api/processFulltextDocument"
    boundary = "----ReFinEGrobidBoundary"
    payload = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="input"; filename="{pdf_path.name}"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode("utf-8") + pdf_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    grobid_request = request.Request(
        grobid_endpoint,
        data=payload,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/xml",
        },
        method="POST",
    )

    with request.urlopen(grobid_request) as response:
        return response.read().decode("utf-8")


def extract_design_context_from_xml(xml_text: str) -> dict[str, str]:
    prompt = f"""
[Paper XML]
{xml_text}
"""

    response = genai.get_client().models.generate_content(
        model=genai.GENAI_MODEL,
        contents=[types.Part.from_text(prompt)],
        config=types.GenerateContentConfig(
            system_instruction="""
You will receive the TEI XML of an HCI research paper.

Extract the following six design context dimensions:
- who
- domain
- modality
- pain_point
- client
- metric

Rules:
1. Return JSON only.
2. If a dimension is absent from the paper, return an empty string.
3. Do not infer unsupported dimensions beyond what is grounded in the paper.

Output format:
{
  "who": String,
  "domain": String,
  "modality": String,
  "pain_point": String,
  "client": String,
  "metric": String
}
            """,
            temperature=0,
        ),
    )

    return json.loads(response.text.replace("```json", "").replace("```", ""))


def extract_design_implications_from_xml(xml_text: str) -> list[dict[str, str]]:
    prompt = f"""
[Paper XML]
{xml_text}
"""

    response = genai.get_client().models.generate_content(
        model=genai.GENAI_MODEL,
        contents=[types.Part.from_text(prompt)],
        config=types.GenerateContentConfig(
            system_instruction="""
You are a knowledgeable assistant who extracts actionable design implications from academic papers.

[Definition of Design Implication]
- Core Definition: Design implications translate empirical findings into actionable insights or knowledge that inform design decisions.
- Purpose: They bridge the gap between empirical research (e.g., fieldwork) and design practice by showing how findings can guide system exploration.
- As Design Knowledge: Design implications are considered a type of design knowledge derived from three primary sources: fieldwork, design practice, and human science theories.
- Practical Utility: They provide practical guidance that designers can directly act upon.
- As Hypotheses: They can also be framed as testable hypotheses, whose validity can be evaluated through empirical implementation or prototyping.

Taxonomy of Design Implications:
- Short Descriptions: Summaries of key empirical findings that highlight the problem context.
- Prescriptions: Concrete, actionable recommendations for design (akin to requirements).
- Abstractions and Meta-abstractions: Generalizable functionalities for existing or new classes of technologies.
- Sensitizing Concepts: Socially-oriented concepts emphasizing relevant social factors and challenging design assumptions.
- Instantiations: Concrete design examples or prototypes that embody abstract principles.

[Extraction Rules]
- If the paper does not seem to provide design implications, or none are clearly identifiable, you MUST return a blank array: [].
- You MUST NOT return too many design implications.
- You MUST only extract content that can be seen as a design implication that the authors are trying to communicate with designers, strictly following the above criteria.
- You MUST NOT include simple raw study results or authors’ findings.
- You MUST NOT treat the authors' explanation of their design choices as design implications.
- You MUST NOT extract from the abstract, introduction, or related work, and/or conclusion sections of the paper.

[Output Specification]
Return an array of JSON objects with the following fields:
- "design_implication": The text of the design implication from the paper, truncated to a maximum of two lines. Minor edits are allowed only to ensure clarity and self-containment.
- "original_paragraph": The full paragraph from which the implication is drawn; the "design_implication" must appear within it.
- "rationale": Explanation of why the text qualifies as a design implication, e.g., containing signals like “implication,” “guideline,” or “recommendation.”
- "paragraph_key": The para_key of the paragraph in the paper; if unavailable, return "".

[Output Format]
[
    {
        "design_implication": String,
        "original_paragraph": String,
        "rationale": String,
        "paragraph_key": String
    },
    ...
]
            """,
            temperature=0,
        ),
    )

    return json.loads(response.text.replace("```json", "").replace("```", ""))


def build_index_entry(design_context: dict[str, str]) -> list[Any]:
    """
    Build the six-slot embedding entry described in the paper.
    Missing dimensions are represented as empty strings.
    """
    index_entry: list[Any] = []
    for dimension in DESIGN_CONTEXT_DIMENSIONS:
        value = design_context.get(dimension, "").strip()
        index_entry.append(genai.get_text_embedding(value) if value else "")
    return index_entry


def build_paper_artifacts(pdf_path: str | Path, paper_id: str | None = None) -> PaperArtifacts:
    pdf_path = Path(pdf_path)
    resolved_paper_id = paper_id or pdf_path.stem
    xml_text = call_grobid(pdf_path)
    design_context = extract_design_context_from_xml(xml_text)
    implications = extract_design_implications_from_xml(xml_text)

    for implication in implications:
        implication["design_implication_embedding"] = genai.get_text_embedding(
            implication["design_implication"]
        )

    return PaperArtifacts(
        paper_id=resolved_paper_id,
        xml_text=xml_text,
        design_context=design_context,
        implications=implications,
        index_entry=build_index_entry(design_context),
    )
