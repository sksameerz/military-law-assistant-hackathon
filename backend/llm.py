import requests
import json
import os
from google import genai
from google.genai import types
from config import OLLAMA_URL, MODEL_LOCAL, MODEL_CLOUD, OLLAMA_TEMPERATURE, GOOGLE_API_KEY

# Initialize Google GenAI client for Cloud/Demo mode
client = None
if GOOGLE_API_KEY:
    client = genai.Client(api_key=GOOGLE_API_KEY)

def generate_json_response(prompt: str, model: str = None, demo_mode: bool = False) -> dict:
    # Determine which mode/model to use
    if demo_mode:
        model = model or MODEL_CLOUD
        return generate_cloud_json_response(prompt, model)
    else:
        model = model or MODEL_LOCAL
        return generate_local_json_response(prompt, model)

def generate_local_json_response(prompt: str, model: str) -> dict:
    url = f"{OLLAMA_URL}/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": OLLAMA_TEMPERATURE,
            "num_predict": 8192
        }
    }
    last_error = "Unknown Error"
    for attempt in range(3):
        try:
            response = requests.post(url, json=payload, timeout=300) # Increased timeout for 31B
            response.raise_for_status()
            
            try:
                resp_json = response.json()
            except ValueError:
                last_error = "Ollama returned a non-JSON response."
                print(f"Ollama Warning on attempt {attempt+1}: {last_error}")
                continue

            data = resp_json.get("response", "")
            if not data or not data.strip():
                continue

            # Intelligent JSON Extraction
            start_dict = data.find('{')
            start_list = data.find('[')
            start_idx = min(start_dict, start_list) if start_dict != -1 and start_list != -1 else max(start_dict, start_list)
                
            if start_idx != -1:
                end_char = '}' if data[start_idx] == '{' else ']'
                end_idx = data.rfind(end_char)
                if end_idx != -1:
                    data = data[start_idx:end_idx+1]
            
            return json.loads(data)
        except Exception as e:
            last_error = e
            print(f"Ollama Error (31B) on attempt {attempt+1}: {e}")
            import time
            time.sleep(2)
    return {"error": f"Ollama 31B failed after 3 attempts. Last error: {str(last_error)}"}

def parse_json_from_text(text: str) -> dict:
    """Robust utility to extract and parse JSON from LLM text responses, ignoring thoughts or markdown backticks."""
    text_stripped = text.strip()
    if "```json" in text_stripped:
        text_stripped = text_stripped.split("```json")[1].split("```")[0].strip()
    elif "```" in text_stripped:
        text_stripped = text_stripped.split("```")[1].split("```")[0].strip()
    
    # Final pass: find the first { and last }
    start = text_stripped.find('{')
    end = text_stripped.rfind('}')
    if start != -1 and end != -1:
        text_stripped = text_stripped[start:end+1]
        
    return json.loads(text_stripped)

def generate_cloud_json_response(prompt: str, model: str) -> dict:
    """Uses Google GenAI SDK for the high-performance demo model strictly using Gemma 4 31B."""
    if not client:
        return {"error": "Google API Client not initialized. Check GOOGLE_API_KEY."}
    
    config = types.GenerateContentConfig(
        temperature=OLLAMA_TEMPERATURE,
        thinking_config=types.ThinkingConfig(include_thoughts=True),
        response_mime_type="application/json"
    )
    
    last_error = "Unknown"
    for attempt in range(4):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=config
            )
            return parse_json_from_text(response.text)
        except Exception as e:
            last_error = str(e)
            print(f"Cloud LLM Error (Gemma 4 31B) on attempt {attempt+1}/4: {e}")
            import time
            time.sleep(1.5)
            
    return {"error": f"Cloud LLM Error (Gemma 4 31B) failed after 4 attempts. Last error: {last_error}"}

def generate_multimodal_response(prompt: str, image_bytes: bytes, demo_mode: bool = True) -> str:
    """Processes physical evidence (images) using multimodal Gemma 4 31B."""
    if not demo_mode:
        return "Multimodal evidence analysis is currently optimized for Cloud/Demo mode."
    
    if not client:
        return "Google API Client not initialized."

    try:
        from PIL import Image
        import io
        
        # Load and optimize image (Resize if too large)
        img = Image.open(io.BytesIO(image_bytes))
        if img.mode != 'RGB':
            img = img.convert('RGB')
            
        max_size = 1024
        if max(img.size) > max_size:
            img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
        
        # Use gemma-4-31b-it strictly as requested
        response = client.models.generate_content(
            model=MODEL_CLOUD,
            contents=[prompt, img]
        )
        return response.text
    except Exception as e:
        import traceback
        print(traceback.format_exc())
        return f"Multimodal Error: {str(e)}"

def generate_json_response_stream(prompt: str, model: str = None, demo_mode: bool = False):
    if demo_mode:
        if not client:
            yield '{"error": "Cloud Client missing"}'
            return
        primary_model = model or MODEL_CLOUD
        last_error = "Unknown"
        for attempt in range(4):
            try:
                response = client.models.generate_content(
                    model=primary_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=OLLAMA_TEMPERATURE,
                        response_mime_type="application/json"
                    )
                )
                yield response.text
                return
            except Exception as e:
                last_error = str(e)
                print(f"Cloud Stream Error on attempt {attempt+1}/4: {e}")
                import time
                time.sleep(1.5)
        yield f'{{"error": "Cloud Stream Error failed after 4 attempts. Last error: {last_error}"}}'
        return

    url = f"{OLLAMA_URL}/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": True,
        "format": "json",
        "options": {
            "temperature": OLLAMA_TEMPERATURE,
            "num_predict": 8192
        }
    }
    try:
        with requests.post(url, json=payload, timeout=300, stream=True) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if line:
                    chunk = json.loads(line)
                    if not chunk.get("done"):
                        yield chunk.get("response", "")
    except Exception as e:
        yield f'{{"error": "LLM Connection Error: {str(e)}"}}'

def chat_response_stream(prompt: str, model: str = None, demo_mode: bool = False):
    if demo_mode and client:
        primary_model = model or MODEL_CLOUD
        
        # 1. Attempt streaming first (with retries)
        for attempt in range(3):
            try:
                response = client.models.generate_content_stream(
                    model=primary_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(temperature=0.4)
                )
                for chunk in response:
                    if chunk.text:
                        yield chunk.text
                return
            except Exception as e:
                print(f"Cloud stream attempt {attempt+1}/3 failed: {e}")
                if attempt < 2:
                    import time
                    time.sleep(1.5)
                    
        # 2. If streaming completely fails, do resilient non-streaming (with retries)
        print("All stream attempts failed. Falling back to robust non-streaming generation with retries...")
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=primary_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(temperature=0.4)
                )
                full_text = response.text
                if full_text:
                    # Stream the full text word-by-word with a micro-delay
                    import time
                    words = full_text.split(" ")
                    for word in words:
                        yield word + " "
                        time.sleep(0.015)
                return
            except Exception as e:
                print(f"Non-stream attempt {attempt+1}/3 failed: {e}")
                if attempt < 2:
                    import time
                    time.sleep(1.5)
                    
        yield "Error: Google Gemma 4 31B Cloud API is currently experiencing a transient 500 error. Please try again."
        return

    model = model or MODEL_LOCAL
    url = f"{OLLAMA_URL}/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": True,
        "options": {"temperature": 0.4}
    }
    try:
        with requests.post(url, json=payload, timeout=300, stream=True) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if line:
                    chunk = json.loads(line)
                    if not chunk.get("done"):
                        yield chunk.get("response", "")
    except Exception as e:
        yield f"Error connecting to LLM: {str(e)}"
