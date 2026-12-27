"""The bot's tests.

Most of their time went into looking for the same picture on the same screen:
a fake game plays back a few screens, and the bot searches each of them for
every button, again and again. `find` always gives the same answer for the
same pixels, so here it remembers its answers. The key is every byte of the
screen and the picture, never which object they are, as tests paint on their
screens. The bot itself does not do this: live screens never repeat.
"""
import functools

from tgbot import vision

_answers = {}
_search = vision.find


@functools.wraps(_search)
def _find(screen, template, threshold, region=None):
    if template is None:
        return None
    where = tuple(region) if region else None
    area = screen[where[1]:where[3], where[0]:where[2]] if where else screen
    key = area.shape, hash(area.tobytes()), template.shape, hash(template.tobytes()), threshold, where
    if key not in _answers:
        _answers[key] = _search(screen, template, threshold, region)
    return _answers[key]


# Before any other module of the bot takes its own name for it.
vision.find = _find
