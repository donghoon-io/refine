from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
from scipy.cluster.hierarchy import linkage, cut_tree
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import normalize

import genai

BACKEND_ROOT = Path(__file__).resolve().parent
DATA_ROOT = Path(os.getenv("REFINE_DATA_ROOT", BACKEND_ROOT / "data"))
PAPER_INDEX_PATH = Path(os.getenv("REFINE_PAPER_INDEX_PATH", DATA_ROOT / "paper_index.json"))
IMPLICATIONS_DIR = Path(os.getenv("REFINE_IMPLICATIONS_DIR", DATA_ROOT / "implications"))
ENTITIES_DIR = Path(os.getenv("REFINE_ENTITIES_DIR", DATA_ROOT / "entities"))


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as read_file:
        return json.load(read_file)


def require_data_file(path: Path, description: str) -> None:
    if path.exists():
        return

    raise FileNotFoundError(
        f"Missing {description}: {path}. "
        "Paper-submission builds do not bundle research assets. "
        "Provide the local data files described in README.md before running recommendations."
    )


def load_paper_index() -> dict[str, list[list[float]]]:
    """
    Expected JSON structure:
    {
        "paper_id_1": [[...], [...], ...],
        "paper_id_2": [[...], [...], ...]
    }

    Each paper maps to an ordered list of embedding vectors aligned with:
    [who, domain, modality, pain_point, client, metric].
    """
    require_data_file(PAPER_INDEX_PATH, "paper index")
    return load_json(PAPER_INDEX_PATH)

def overarching_implication(cluster, keywords):
    cluster_list_arr = []
    for index, item in enumerate(cluster):
        try:
            data = load_json(ENTITIES_DIR / f"{item['paper_id']}.json")
            temp_text = f"(i) Target user: {data['who'] if 'who' in data and data['who'] != '' else 'N/A'}, (ii) Domain: {data['domain'] if 'domain' in data and data['domain'] != '' else 'N/A'}, (iii) Modality: {data['modality'] if 'modality' in data and data['modality'] != '' else 'N/A'}, (iv) Pain point: {data['pain_point'] if 'pain_point' in data and data['pain_point'] != '' else 'N/A'}, (v) Client: {data['client'] if 'client' in data and data['client'] != '' else 'N/A'}, (vi) Metric: {data['metric'] if 'metric' in data and data['metric'] != '' else 'N/A'}"
        except Exception:
            temp_text = ""

        cluster_list_arr.append(f'''
            [Design implication {index+1}]
            - Implication: {item["implication"]}
            - Source text of the implication: {item["original_paragraph"]}
            - Design context: {temp_text}

        ''')
    cluster_list = "".join(cluster_list_arr)
    
    return genai.generate_cluster_summary(cluster_list, keywords)


def get_embeddings(text):
    return genai.get_text_embedding(text)

def cosine_similarity(A, B):
    numerator = np.dot(A, B)
    denominator = np.linalg.norm(A) * np.linalg.norm(B)
    return numerator / denominator


def paper_list_file_name(entity_list, paper_index, paper_number=8):
    non_empty_entities = [s for i, s in enumerate(entity_list) if s != ""]
    non_empty_indice = [i for i, s in enumerate(entity_list) if s != ""]

    if not non_empty_entities:
        return list(paper_index.keys())[:paper_number]

    query_embedding = sum(np.array(get_embeddings(item)) for item in non_empty_entities)
    paper_ids = list(paper_index.keys())
    arr = [
        cosine_similarity(
            query_embedding,
            sum(np.array(embedding) for index, embedding in enumerate(embeddings) if index in non_empty_indice),
        )
        for embeddings in paper_index.values()
    ]

    top_indices = np.argsort(arr)[-paper_number:][::-1]
    return [paper_ids[item] for item in top_indices]

def design_implication_candidates(file_names):
    design_implication_list = []

    for item in file_names:
        implication_path = IMPLICATIONS_DIR / f"{item}.json"
        require_data_file(implication_path, f"implications for paper '{item}'")
        data = load_json(implication_path)
        implications = [{"implication": elem["design_implication"], "original_paragraph": elem["original_paragraph"], "paper_id": item, "embedding": elem["design_implication_embedding"]} for elem in data]
        design_implication_list += implications
    return design_implication_list

def similar_design_implications(design_implications, entity_list, max_num=20):
    temp = sum([np.array(get_embeddings(item)) for item in entity_list])
    arr = [cosine_similarity(temp, x["embedding"]) for x in design_implications]
    
    top_indices = np.argsort(arr)[::-1]
    
    return [design_implications[item] for item in top_indices[:max_num]]

def implication_recommendation(keyword_list, top_clusters=8):
    paper_index = load_paper_index()
    file_names = paper_list_file_name(keyword_list, paper_index)
    design_implication_list = design_implication_candidates(file_names)
    sorted_design_implication_list = similar_design_implications(design_implication_list, keyword_list, max_num=40)
    
    top_recommendations = sorted_design_implication_list[:40]
    if len(top_recommendations) < 2:
        return []
    
    embeddings_array = np.vstack([text["embedding"] for text in top_recommendations])
    embeddings_array = normalize(embeddings_array)

    
    top_clusters = max(2, min(int(top_clusters), 10))

    complete_clustering = linkage(embeddings_array, method="average", metric="cosine")
    silhouette_scores = []

    max_cluster_count = min(top_clusters, len(top_recommendations))
    candidate_cluster_range = range(2, max_cluster_count)

    for n_clusters in candidate_cluster_range:
        cluster_labels = cut_tree(complete_clustering, n_clusters=n_clusters).reshape(-1,)
        score = silhouette_score(embeddings_array, cluster_labels, metric="cosine")
        silhouette_scores.append(score)

    if not silhouette_scores:
        best_n_clusters = 2
    else:
        best_n_clusters = list(candidate_cluster_range)[int(np.argmax(silhouette_scores))]
    
    cluster_labels = cut_tree(complete_clustering, n_clusters=best_n_clusters).reshape(-1,)
    
    groups = defaultdict(list)
    for idx, label in enumerate(cluster_labels):
        groups[label].append(top_recommendations[idx])
    
    cluster_jsons = []
    for label, group in groups.items():
        cluster = []
        for item in group:
            cluster.append(item)
        cluster_jsons.append(cluster)
    
    def build_cluster_output(item):
        summary = overarching_implication([{"implication": i["implication"], "original_paragraph": i["original_paragraph"], "paper_id": i["paper_id"]} for i in item], keyword_list)
        return {
            "context_comparison": summary["context_comparison"],
            "relation_list": summary["relation_list"],
            "overarching_design_implication": summary["overarching_design_implication"],
            "translated_design_implication": summary["translated_design_implication"],
            "translated_design_implication_action": summary["translated_design_implication_action"],
            "implications": [
                {
                    "paper_id": i["paper_id"],
                    "implication": i["implication"],
                    "original_paragraph": i["original_paragraph"]
                } for i in item
            ]
        }

    with ThreadPoolExecutor(max_workers=min(len(cluster_jsons), 8)) as executor:
        output_recommendations = list(executor.map(build_cluster_output, cluster_jsons))

    return output_recommendations
