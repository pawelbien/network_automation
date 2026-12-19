# network_automation/__init__.py

from importlib.metadata import PackageNotFoundError, version

# Single source of truth is pyproject.toml's [project] version; read it
# from the installed package metadata instead of duplicating it here.
try:
    __version__ = version("network-automation")
except PackageNotFoundError:  # running from a checkout without install
    __version__ = "0+unknown"
