import os
import json
import requests


def emb_provider_api(provider, text):
    HF_ROUTER = "https://router.huggingface.co/"
    PROVIDER = "hf-inference"
    URI = "/models/intfloat/multilingual-e5-large/pipeline/feature-extraction"
    API_URL = HF_ROUTER + PROVIDER + URI
    headers = {
        "Authorization": f"Bearer {provider['token']}",
    }
    payload = {
        "inputs": text,
    }
    response = requests.post(API_URL, headers=headers, json=payload, timeout=8)

    if response.status_code != 200:
        raise Exception(f"HF API Error {response.status_code}: {response.text}")

    res_json = response.json()

    if not isinstance(res_json, list):
        raise Exception(f"Unexpected response from HF API: {res_json}")

    vector = res_json
    return vector, 512
