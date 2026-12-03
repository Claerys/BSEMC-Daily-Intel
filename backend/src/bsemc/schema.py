"""Imports every module's models so Alembic and tests see the whole schema."""

from .analysis import models as _analysis  # noqa: F401
from .core import jobs as _jobs  # noqa: F401
from .delivery import models as _delivery  # noqa: F401
from .documents import models as _documents  # noqa: F401
from .evaluation import models as _evaluation  # noqa: F401
from .events import models as _events  # noqa: F401
from .evidence import models as _evidence  # noqa: F401
from .knowledge import models as _knowledge  # noqa: F401
from .llm import models as _llm  # noqa: F401
from .prices import models as _prices  # noqa: F401
from .scoring import models as _scoring  # noqa: F401
from .sources import models as _sources  # noqa: F401
from .universe import models as _universe  # noqa: F401
