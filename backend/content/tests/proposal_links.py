"""The shape of the link of a new proposal or diagnostic: a name, a hyphen and eight random letters."""

import re

# Written again here on purpose: read from the code, any change to it would pass.
_LETTERS = re.compile(r'-[bcdfghjkmnpqrstvwxz]{8}\Z')


def name_in_link(link):
    """The part of a new link before its letters. It fails when the link does not end in them."""
    name, endings = _LETTERS.subn('', link)
    assert endings == 1, f'«{link}» does not end in a hyphen and eight random letters.'
    return name
