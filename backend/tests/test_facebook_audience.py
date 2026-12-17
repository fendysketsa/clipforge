"""The Reels composer must prove Public without inventing an audience control."""
import re

import facebook_browser as browser


class Node:
    def __init__(self, role, name='', *, text=None, checked=False, visible=True, children=()):
        self.role = role
        self.name = name
        self.text = name if text is None else text
        self.checked = checked
        self.visible = visible
        self.children = list(children)

    def descendants(self):
        for child in self.children:
            yield child
            yield from child.descendants()

    def is_visible(self):
        return self.visible

    def is_checked(self):
        if self.role not in {'radio', 'menuitemradio'}:
            raise RuntimeError('not checkable')
        return self.checked

    def get_attribute(self, name):
        return 'true' if name == 'aria-checked' and self.checked else None

    def check(self, timeout=0):
        if self.role not in {'radio', 'menuitemradio'}:
            raise RuntimeError('not checkable')
        self.checked = True

    def click(self, timeout=0):
        self.checked = True

    def inner_text(self, timeout=0):
        return self.text


def matches(pattern, value):
    if hasattr(pattern, 'search'):
        return bool(pattern.search(value))
    return str(pattern).casefold() in value.casefold()


class Locator:
    def __init__(self, nodes):
        self.nodes = list(nodes)

    def count(self):
        return len(self.nodes)

    @property
    def first(self):
        return self.nodes[0]

    def get_by_role(self, role, name=None):
        pool = []
        for node in self.nodes:
            pool.append(node)
            pool.extend(node.descendants())
        return Locator(node for node in pool
                       if node.role == role and (name is None or matches(name, node.name)))

    def get_by_text(self, pattern):
        pool = []
        for node in self.nodes:
            pool.append(node)
            pool.extend(node.descendants())
        return Locator(node for node in pool if matches(pattern, node.text))


class Keyboard:
    def __init__(self):
        self.pressed = []

    def press(self, key):
        self.pressed.append(key)


class Page:
    def __init__(self, nodes):
        self.nodes = nodes
        self.keyboard = Keyboard()

    def get_by_role(self, role, name=None):
        return Locator(self.nodes).get_by_role(role, name)

    def get_by_text(self, pattern):
        return Locator(self.nodes).get_by_text(pattern)


def test_inline_public_audience_is_proof():
    page = Page([Node('button', 'Audiens Publik')])
    assert browser.reel_public_audience(page) is True


def test_page_reel_without_audience_control_is_public_but_profile_is_not():
    page = Page([Node('button', 'Berikutnya')])
    assert browser.reel_public_audience(page, page_destination=True) is True
    assert browser.reel_public_audience(page) is False


def test_non_public_selector_is_opened_and_public_is_selected():
    public = Node('radio', 'Publik', checked=False)
    dialog = Node('dialog', 'Audiens postingan', children=[public])
    page = Page([Node('button', 'Audiens Teman'), dialog])
    assert browser.reel_public_audience(page) is True
    assert public.checked is True
    assert page.keyboard.pressed == ['Escape']


def test_non_public_selector_without_public_option_stays_blocked():
    dialog = Node('dialog', 'Audiens postingan', children=[Node('radio', 'Teman', checked=True)])
    page = Page([Node('button', 'Audiens Teman'), dialog])
    assert browser.reel_public_audience(page) is False
