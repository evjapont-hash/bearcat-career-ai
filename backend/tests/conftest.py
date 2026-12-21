import os
import tempfile

# Isolated DB + no external providers for tests.
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db".replace("\\", "/")
os.environ["LLM_PROVIDER"] = "none"
os.environ["SERPAPI_KEY"] = ""
os.environ["TAVILY_API_KEY"] = ""
os.environ["STRIPE_SECRET_KEY"] = ""
os.environ["DEV_MODE"] = "true"
