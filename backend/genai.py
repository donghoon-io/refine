from google import genai
from google.genai import types
import base64
import json
import os
import utils

GENAI_MODEL = "gemini-2.0-flash"
EMBEDDING_MODEL = "text-embedding-004"
API_KEY = os.getenv("GEMINI_API_KEY", "")


def get_client():
  return genai.Client(api_key=API_KEY)


def get_text_embedding(text):
  response = get_client().models.embed_content(
      model=EMBEDDING_MODEL,
      contents=text,
  )

  if hasattr(response, "embeddings") and response.embeddings:
    return response.embeddings[0].values

  if hasattr(response, "embedding") and response.embedding:
    return response.embedding.values

  raise ValueError("Gemini embedding response did not contain an embedding.")


def elicit_design_info(image):
  image1_1 = types.Part.from_bytes(
      data=base64.b64decode(image),
      mime_type="image/png",
  )

  client = get_client()
  response = client.models.generate_content(
    model=GENAI_MODEL,
    contents=["image", image1_1],
    config=types.GenerateContentConfig(
        system_instruction="""
You are a helpful assistant who detects the following entities of the interface design.

[Rule]
Your response must be in JSON format, containing the following keys:
- "who": The target user (e.g., user persona, demographics, or intended audience).
- "domain": The industry or field the design is intended for.
- "modality": The primary mode of interaction or medium used in the design.
- "pain_point": The main problem or challenge the design addresses for the user.
- "client": The entity or stakeholder commissioning or benefiting from the users interacting with the design. If it's a specific company, do not return its name; return its industry instead.
- "metric": The key performance indicator (KPI) used to measure the design's success.

[Entity detection criteria]
- Each entity should be explicitly visible in the design. If an entity is only inferable or has multiple possible interpretations, return an empty string ("").
- Entities must be consistently present across all screens in the design. If an entity is only applicable to some parts but not others, return "".
- The design might contain highly specific examples, but you should generalize the target user and goal when describing entities.

[Missing information]
- If a particular entity cannot be determined from the design, you must return "" for that key.

[Output format]
{{
      "who": String,
      "domain" String,
      "modality" String,
      "pain_point" String,
      "client" String,
      "metric" String
}}
      """,
        temperature=0,
        seed=1234
    ),
  )
  output = json.loads(response.text.replace("```json", "").replace("```", ""))
  
  return output



def elicit_html(image):
  image1_1 = types.Part.from_bytes(
      data=base64.b64decode(image),
      mime_type="image/png",
  )

  client = get_client()
  response = client.models.generate_content(
    model=GENAI_MODEL,
    contents=["image", image1_1],
    config=types.GenerateContentConfig(
        system_instruction="""
Using the user-provided key screen(s) for a mobile app, reconstruct the screens as compact HTML that preserves their semantic structure and layout well enough to support action-item visualization. Favor simplified placeholder stand-ins when exact reproduction would be unnecessarily expensive.

[Rule]
1. The output should be in a JSON format
2. It should consist of "html" and "screen_number"
- "html": a string array that contains the HTML code for each screen
- "screen_number": the number of screens
3. You must not include any comment, image, or SVG code in HTML. Also, you don't have to line-break.
4. Keep each HTML as short as possible.
5. Each component (e.g., div, p, etc.) of the HTML must have its distinct identifier (e.g., <div id="AA">).
6. The styling should be included in-line within the HTML code.


[Requirements for generating HTML code and style]

1. Layout and Alignment
- Every screen must have a width of 200px.
- For the height, you must use the min-height and automatically set the min-height value such that the screen maintains the same aspect ratio (height-to-width) as the original images. Don't make the min-height value too low; the height should at least be twice of the width
- Every screen must have the same width and height.
- The rendering of HTML must be the same as the attached image.
- Do not use an abstract positioning.
- If you want to add something which has 'position: absolute' as its style, its direct parent must have 'position: relative'.

2. Styling Consistency
- Apply a consistent corner radius and background shadow to all screens.
- Match font sizes precisely, proportionate to the screen's width to ensure proper relative scaling among text components and in relation to the screen size. It's totally fine to have a font size lower than 10px, and even 7px.
- Accurately represent the background color

3. Images
- For any screen element defined as an image (type: "IMAGE" in the JSON), illustrate it using a placeholder gradient container (i.e., 'div') whose colors match the original images. You must not return the image with the base64 data or html url as a source.

4. Component Arrangement
- Use Flexbox to arrange items in horizontal or vertical order, ensuring accuracy in the representation of views.

5. Interactivity and Behavior
- For any tab bars (i.e., the menu bar at the bottom of the screen) present on the screen, you must ensure position: sticky; margin-top: auto; bottom: 0;

6. Icons
- Use emojis to represent icons where applicable.

7. Completeness
- Preserve the visible semantic structure, screen regions, and important UI components so later edit operations remain meaningful.
- It is acceptable to simplify fine-grained visual details when a lighter-weight placeholder would communicate the same component role.


[Output format]

{{
    "html": [String], // the HTML code for each screen
    "screen_number": Int // the number of screens in the photo
}}
      """,
        temperature=0,
    ),
  )
  output = json.loads(response.text.replace("```json", "").replace("```", ""))
  
  return output

def generate_actionable_guidances(image, overall_design_goal, design_implications):
  image_part = types.Part.from_bytes(
      data=base64.b64decode(image),
      mime_type="image/png",
  )
  design_implication_list = f"[Overall design goal]\n{overall_design_goal}\n\n[Design implications]\n"+"\n".join([f'- Design implication {index+1}: {item}' for index, item in enumerate(design_implications)])

  text_part = types.Part.from_text(design_implication_list)
  
  client = get_client()

  response = client.models.generate_content(
      model=GENAI_MODEL,
      contents=[text_part, image_part],  # Pass both text and image
      config=types.GenerateContentConfig(
          system_instruction="""
The user will provide (i) an image of their design prototype featuring mobile screens, (ii) overall design goal, and (iii) design implications to consider. Your task is to generate up to three actionable design changes that the user can make to the screen, based on the provided design implications and centered on the overall design goal.

[Rules]
1. You must think in a step-by-step way to be sure you have the right change to make derived from the user-provided design.
2. Generate a maximum of three actionable design changes. You may synthesize multiple design implications to form a single cohesive change, or focus on the most impactful implications provided.
3. The output should be an array of JSON objects (maximum length of 3), where each object contains:
- "change_to_make": A specific design change the user should implement.
- "is_visible": Whether the proposed change is a visually perceptible modification on the provided screens. (Criteria: 1. Can the change be directly displayed on the screen? 2. Does it require an additional screen to signal the feature, or can it be incorporated into existing screens? 3. Can the change be delivered through visual element?)
- "chain_of_thoughts": The chain-of-thoughts reasoning process of why you derived the change to make from the inputs. Think step by step: (1) Understand the relevant design implication(s) and their effect on UI, (2) Analyze the provided screens to check if the implication is already addressed, (3) Derive a creative and actionable change aligned with the overall design goal. Limit the output to three lines.
- "applicable_screens": The indices of the screens (starting from 1) where the change should be applied. If a change applies to only one screen, return an array with a single integer. However, there must be at least one element for "applicable_screens".
4. Be as creative as possible, instead of simply suggesting adding a single button or label.
5. Each change must be unique from each other.

[Output format]
[
    {
        "change_to_make": String,
        "is_visible": Boolean,
        "chain_of_thoughts": String,
        "applicable_screens": [Int]
    }, ...
]
          """,
          temperature=1,
      ),
  )

  output = json.loads(response.text.replace("```json", "").replace("```", ""))
  return output

def modify_design(user_request, original_html):
  text_part = types.Part.from_text(f'''
[Request]
{user_request}

[HTML]
{original_html}
''')
  
  client = get_client()

  response = client.models.generate_content(
      model=GENAI_MODEL,
      contents=[text_part],
      config=types.GenerateContentConfig(
          system_instruction="""
The user will provide: (i) an HTML representation of mobile screens and (ii) a request. Your task is to modify the HTML representation of the mobile screens to reflect the user's request.
Add, remove, or modify only the necessary parts of the HTML to reflect the user's request. Keep all unchanged parts exactly as they are to minimize the output length.

[Rules]

1. Return a JSON, which contains the list of edits for "add", "remove", and "modify".
2. Ensure that all changes are self-contained, meaning the updates should only be based on 'what is statically visible' in the provided representation. For instance, accurately represent the change on the screen, while not including animations, etc.
3. The output does not need to function as a working demo, but must be reflecting the user-requested edit clearly.
4. Make sure you follow the general design guidelines for designing a mobile app, aligning with the user's expectations.
5. You don't need to line-break when returning the output HTML.
6. If you want to add something which has 'position: absolute' as its style, its direct parent must have 'position: relative'.
7. Make sure you don't accidentally remove all the contents.


[Types of edits you can make]

1. Add
- The style of the newly added element must align well with the existing elements.
- Be as descriptive and pixel-level perfect as possible.
- Do not include an image; if you must include an image, include an alternative container with a gradient background as a placeholder instead.
- Do not include a svg; if you must include an embellishment, include an emoji to represent it.
- Instead of simply adding a single button or label, accurately represent the feature that can showcase the element in a descriptive manner. For example, actively include a sample data or preview for the feature.
- When adding, the referenced element must be in the same hierarchy level of HTML DOM.
- Output format:
{{
    "element_code": String, // an HTML code to add, with a unique id assigned to its container
    "position": String, // "above": the new element should be inserted above/before the "to" element, "below": the new element should be inserted below/after the "to" element
    "reference_element_id": String, // the id of the element that this element should follow/be followed
    "rationale": String
}}

2. Remove
- Output format:
{{
    "reference_element_id": String, // the id of the element to be removed
    "rationale": String
}}

3. Modify
- When a certain element should be modified, target the smallest possible (lower-level) DOM elements to avoid redundant updates.
- Do not modify parent or sibling elements unless absolutely required for the change to work.
- Do not include an image; if you must include an image, include an alternative container with a gradient background as a placeholder instead.
- Do not include a svg; if you must include an embellishment, include an emoji to represent it.
- Output format:
{{
    "reference_element_id": String, // an id for the element that needs to be changed
    "edited_element: String, // an HTML code for the modified element
    "rationale": String
}}

[Output format]
{{
    "add": [
        {{
            "element_code": String,
            "position": String,
            "reference_element_id": String,
            "rationale": String
        }},
        ...
    ],
    "remove": [
        {{
            "reference_element_id": String,
            "rationale": String
        }},
        ...
    ],
    "modify": [
        {{
            "reference_element_id": String,
            "edited_element": String,
            "rationale": String
        }},
        ...
    ]
}}
          """,
          temperature=1,
      ),
  )

  output = json.loads(response.text.replace("```json", "").replace("```", ""))

  iterated_output = utils.apply_edits(original_html, output)
  
  return iterated_output



def generate_cluster_summary(cluster_list, keywords):
    text_part = types.Part.from_text(f'''
[Designer's design context]
(i) Target user: {keywords[0] if keywords[0] != "" else 'N/A'}
(ii) Domain: {keywords[1] if keywords[1] != "" else 'N/A'}
(iii) Modality: {keywords[2] if keywords[2] != "" else 'N/A'}
(iv) Pain point: {keywords[3] if keywords[3] != "" else 'N/A'}
(v) Client: {keywords[4] if keywords[4] != "" else 'N/A'}
(vi) Metric: {keywords[5] if keywords[5] != "" else 'N/A'}

[Design implications]
{cluster_list}
''')
  
    client = get_client()

    response = client.models.generate_content(
        model=GENAI_MODEL,
        contents=[text_part],
        config=types.GenerateContentConfig(
            system_instruction="""
The user will provide a set of design implications, and your role is to find the comparison between the design implications' design context and the designer's design context and summarize to tailor it to the designer's provided design context.
                
[Rule]
1. A design implication refers to actionable insights or recommendations derived from research findings that inform the design or improvement of interactive systems and technologies
2. **Conflict Handling:** If the provided design implications contain conflicting ideas or recommendations, you must prioritize the implication that most closely aligns with the designer's design context.
3. Return in JSON format, consisting of four entities: "context_comparison", "overarching_design_implication", "translated_design_implication", and "rationale".

(i) "context_comparison": the comparison between the design implications' design context and the designer's design context
- Follow the following format: "Among the provided design implications, A, B, ... have similar design contexts as yours, where (comparison). C, D, ... do not, where (contrast)."
- Here, A, B, C, ... refers to the number of the design implication.
- Even if the design implication's context and the designer's context slightly differs, if they are similar in some aspects, describe them as similarities.
- Even if the design implications are considered different from the designer's design context, if they have some similarities, mention them while describing contrast.

(ii) "relation_list": a string array, each of which describes a concise one-line relation between each design implication and the designer's design context.
- Here, relation is defined as 'the way the design implication is driven in relation to its design targets'
- Follow the following format: "The authors derived the design implication by focusing on the characteristics of design targts of (describe characteristics of the design implication's design target)"

(iii) "overarching_design_implication": the concise, consolidated summary of the "relation_list".
- Follow the following format: "Overall, the implications from these papers highlight (one-line summary)."

(iv) "translated_design_implication": the consolidated summary of the provided design implications, tailored to the designer's design context
- Do not return the rationale. Only return a one-line, concise statement of 'what the designer should do'.
- Do not stick to individual design implication's keywords, domains, or modalities. Make them tailored to the designer's design context.
- Do not return too generic solutions (e.g., calling for making something 'usable', 'useful', or 'intuitive'). Return design implication that is highly specific to the designer's design context, translated from the overaching desin implication.
- Follow the following format: "This implies that (brief explanation of what designer can consider in their design context)."

(v) "translated_design_implication_action": the actionable statement of the "translated_design_implication"
- Do not return the rationale. Only return a one-line, concise statement of 'what the designer should do specifically'.
- It must start with verb directing what designer should do. Thus, do not include an indecisive verbiage like 'consider' or 'prioritize.'
- Similar to "translated_design_implication", do not return too generic solutions (e.g., calling for making something 'usable', 'useful', or 'intuitive'). Return design implication that is highly specific to the designer's design context, translated from the overaching desin implication.

(vi) "rationale": a one-line, chain-of-thought reasoning for returning the design implication as above


4. It's okay to include a technology name in "overarching_design_implication", but don't include the specific name of the service

[Output format]
{
    "context_comparison": String,
    "relation_list": [String],
    "overarching_design_implication": String,
    "translated_design_implication": String,
    "translated_design_implication_action": String,
    "rationale": String
}
            """,
            temperature=1,
        ),
    )

    output = json.loads(response.text.replace("```json", "").replace("```", ""))

    return output
