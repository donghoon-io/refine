from bs4 import BeautifulSoup

def apply_edits(html, edits):
    soup = BeautifulSoup(html, 'html.parser')

    for add in edits.get('add', []):
        reference_element = soup.find(id=add['reference_element_id'])
        if reference_element:
            new_element = BeautifulSoup(add['element_code'], 'html.parser')
            if add['position'].lower() == "above":
                reference_element.insert_before(new_element)
            else:
                reference_element.insert_after(new_element)

    for remove in edits.get('remove', []):
        element = soup.find(id=remove['reference_element_id'])
        if element:
            element.decompose()

    for modify in edits.get('modify', []):
        element = soup.find(id=modify['reference_element_id'])
        if element:
            new_element = BeautifulSoup(modify['edited_element'], 'html.parser')
            element.replace_with(new_element)

    return str(soup)