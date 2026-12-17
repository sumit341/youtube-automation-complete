import os 
import google.generativeai as genai 
 
def generate_youtube_content(topic_title): 
    print(f"?? Generating script for: '{topic_title}' using Free Gemini AI...") 
    api_key = os.getenv("GEMINI_API_KEY") 
    if not api_key: 
        print("? Error: GEMINI_API_KEY environment variable not found!") 
        return None 
    genai.configure(api_key=api_key) 
    model = genai.GenerativeModel('gemini-1.5-flash') 
    prompt = f"Create a viral YouTube video script about: '{topic_title}'." 
    try: 
        response = model.generate_content(prompt) 
        print("? Script generated successfully!") 
        return response.text 
    except Exception as e: 
        print(f"? Error: {e}") 
        return None 
