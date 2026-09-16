"""Re-export shim: `rules` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.engine.rules directly.
"""

from miri_framework.engine.rules import FILE_OPERATORS as FILE_OPERATORS
from miri_framework.engine.rules import FILE_RULE_SCHEMA as FILE_RULE_SCHEMA
from miri_framework.engine.rules import KEY_ARGUMENTS as KEY_ARGUMENTS
from miri_framework.engine.rules import KEY_BINDING as KEY_BINDING
from miri_framework.engine.rules import KEY_CHECK as KEY_CHECK
from miri_framework.engine.rules import KEY_DOCUMENT as KEY_DOCUMENT
from miri_framework.engine.rules import KEY_OPERATOR as KEY_OPERATOR
from miri_framework.engine.rules import KEY_OPERATORS as KEY_OPERATORS
from miri_framework.engine.rules import KEY_REQUIRED as KEY_REQUIRED
from miri_framework.engine.rules import KEY_RULE as KEY_RULE
from miri_framework.engine.rules import KEY_SCHEMA as KEY_SCHEMA
from miri_framework.engine.rules import (
    OPERATOR_DOCUMENT_SCHEMA_VALID as OPERATOR_DOCUMENT_SCHEMA_VALID,
)
from miri_framework.engine.rules import OPERATOR_NATIVE as OPERATOR_NATIVE
from miri_framework.engine.rules import CheckImplementation as CheckImplementation
from miri_framework.engine.rules import Rule as Rule
from miri_framework.engine.rules import RuleError as RuleError
from miri_framework.engine.rules import RuleSet as RuleSet
from miri_framework.engine.rules import get_rules as get_rules
from miri_framework.engine.rules import load_rules as load_rules
