import pytest

from app.parser import extract_symbols


def test_parse_python_functions_and_classes():
    code = '''
"""Module docstring."""

def standalone_function(x: int, y: int = 0) -> int:
    """Adds x and y."""
    return x + y

class Calculator:
    """Simple calculator class."""
    
    def __init__(self, initial: int = 0):
        self.total = initial

    async def add_async(self, value: int) -> int:
        """Asynchronously adds a value."""
        self.total += value
        return self.total
'''
    symbols = extract_symbols(code, "python")
    assert len(symbols) == 4

    # Standalone function
    fn = next(s for s in symbols if s.name == "standalone_function")
    assert fn.symbol_type == "function"
    assert fn.parent_class is None
    assert "def standalone_function" in (fn.signature or "")
    assert fn.docstring == "Adds x and y."
    assert fn.start_line == 4

    # Class
    cls = next(s for s in symbols if s.name == "Calculator")
    assert cls.symbol_type == "class"
    assert cls.docstring == "Simple calculator class."

    # Methods
    init = next(s for s in symbols if s.name == "__init__")
    assert init.symbol_type == "method"
    assert init.parent_class == "Calculator"

    async_method = next(s for s in symbols if s.name == "add_async")
    assert async_method.symbol_type == "method"
    assert async_method.parent_class == "Calculator"
    assert "async def" in (async_method.signature or "")


def test_parse_javascript_functions_and_methods():
    code = """
/** JSDoc for computeTotal */
function computeTotal(items) {
    return items.reduce((a, b) => a + b, 0);
}

export const fetchUser = async (userId) => {
    return api.get(`/users/${userId}`);
};

class AuthController {
    /** Validates token */
    async validateToken(token) {
        return jwt.verify(token);
    }
}
"""
    symbols = extract_symbols(code, "javascript")
    names = {s.name for s in symbols}
    assert "computeTotal" in names
    assert "fetchUser" in names
    assert "AuthController" in names
    assert "validateToken" in names

    compute = next(s for s in symbols if s.name == "computeTotal")
    assert compute.docstring is not None
    assert "JSDoc for computeTotal" in compute.docstring

    fetch = next(s for s in symbols if s.name == "fetchUser")
    assert fetch.symbol_type == "function"
    assert "fetchUser" in (fetch.signature or "")


def test_parse_typescript_interfaces_and_types():
    code = """
interface User {
    id: string;
    name: string;
}

export function processUser(user: User): boolean {
    return Boolean(user.name);
}
"""
    symbols = extract_symbols(code, "typescript")
    assert any(s.name == "processUser" for s in symbols)


def test_parse_unsupported_language():
    with pytest.raises(ValueError, match="Unsupported language"):
        extract_symbols("print('hello')", "ruby")
