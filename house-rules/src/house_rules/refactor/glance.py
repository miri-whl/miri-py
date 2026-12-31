"""Names whose use is plain from the text, which need no question.

Asking Pyrefly about a name takes longer than reading every file, so the scan
asks only about names a glance leaves in doubt. A glance never calls a name
unused. It can only say that one is used, and it says so in three cases: a file
imports the name and goes on to use it, the name's own file calls or reads it,
or its own class reaches it through `self`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from typing import Final

from house_rules.refactor.mentions import Form, WordIndex, WordPlace
from house_rules.refactor.names import Classes, Definition
from house_rules.refactor.source import MODULE_SEPARATOR, module_name
from house_rules.refactor.wire import Spot

_OWN: Final[tuple[str, ...]] = ("self.", "cls.")


class Glance:
    """Finds the names the text alone shows a use of."""

    def __init__(self, defined: Iterable[Definition], index: WordIndex) -> None:
        """Take what the repo defines and writes.

        Args:
            defined: Every name the scanned files define.
            index: Where the repo's text writes each name.
        """
        known = tuple(defined)
        self._index = index
        self._classes = Classes(known)
        self._written = {
            Spot(one.path, position) for one in known for position in one.positions
        }
        self._sharing = Counter(one.word for one in known if not one.is_method)

    def is_used(self, one: Definition) -> bool:
        """Whether a use outside the tests is plain to see.

        Args:
            one: The name.

        Returns:
            True when it is; False when Pyrefly has to be asked.
        """
        if one.is_method:
            return self._is_reached_through_self(one)
        if one.class_name or self._sharing[one.word] > 1:
            return False
        return self._is_used_at_home(one) or self._is_imported_and_used(one)

    def _is_reached_through_self(self, one: Definition) -> bool:
        """Whether a method's own class uses it.

        Args:
            one: The method.

        Returns:
            True for `self.<name>` in another part of the class.
        """
        owner = self._classes.owner_of(one)
        if owner is None:
            return False
        text = self._index.texts[one.path]
        return any(
            text.endswith(_OWN, 0, place.offset)
            for place in self._places_at_home(one)
            if owner.holds(place.spot)
        )

    def _is_used_at_home(self, one: Definition) -> bool:
        """Whether a name's own file uses it.

        Args:
            one: A function, a class or a constant.

        Returns:
            True when it is read, or called for a function: a local variable
            often has a function's name.
        """
        text = self._index.texts[one.path]
        return any(
            not text.endswith(MODULE_SEPARATOR, 0, place.offset)
            and one.is_used_by(text, place.offset + len(one.word))
            for place in self._places_at_home(one)
        )

    def _is_imported_and_used(self, one: Definition) -> bool:
        """Whether another file imports a name and goes on to use it.

        Args:
            one: A function, a class or a constant.

        Returns:
            True when a file outside the tests does, from the same top package.
        """
        package = module_name(one.path).partition(MODULE_SEPARATOR)[0]
        return any(
            found.is_use_of(one.word, package)
            for path in self._index.offsets[one.word]
            if path != one.path and self._index.is_live_code(path)
            for found in self._index.code(path).imports
        )

    def _places_at_home(self, one: Definition) -> Iterator[WordPlace]:
        """Where a name's own file writes it as code, outside its definition.

        Args:
            one: The name.

        Yields:
            Each place.
        """
        home = one.path
        if not self._index.is_live_code(home):
            return
        for place in self._index.placed(home, one.word):
            # A place among the written ones defines another name spelled the same.
            if one.holds(place.spot) or place.spot in self._written:
                continue
            if self._index.form_of(place.spot) is Form.CODE:
                yield place
