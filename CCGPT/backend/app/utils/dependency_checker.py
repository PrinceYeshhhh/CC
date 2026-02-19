"""
Dependency availability checker
Enhanced error handling for optional dependencies
"""

import importlib
import os
import structlog
from typing import Dict, Any, Optional, List
from dataclasses import dataclass

logger = structlog.get_logger()


def _is_fast_startup() -> bool:
    """In development, only check core deps for fast startup."""
    return os.getenv("ENVIRONMENT", "development").lower() == "development"


@dataclass
class DependencyInfo:
    """Information about a dependency"""
    name: str
    required: bool
    available: bool
    version: Optional[str] = None
    fallback_available: bool = False
    error_message: Optional[str] = None


class DependencyChecker:
    """Check availability of optional dependencies and provide fallbacks"""
    
    def __init__(self):
        self.dependencies = {}
        if _is_fast_startup():
            self._check_core_dependencies()
        else:
            self._check_all_dependencies()
    
    def _check_core_dependencies(self):
        """Fast path: only check required deps (development startup)."""
        self._check_dependency("fastapi", required=True)
        self._check_dependency("sqlalchemy", required=True)
        self._check_dependency("redis", required=True)
        self._check_dependency("chromadb", required=True)
        logger.info("Dependency check (fast mode): core dependencies verified")
    
    def _check_all_dependencies(self):
        """Check all known dependencies"""
        # Core dependencies (required)
        self._check_dependency("fastapi", required=True)
        self._check_dependency("sqlalchemy", required=True)
        self._check_dependency("redis", required=True)
        self._check_dependency("chromadb", required=True)
        
        # Optional dependencies with fallbacks
        self._check_dependency("magic", required=False, fallback_module="mimetypes")
        self._check_dependency("googletrans", required=False, fallback_module="langdetect")
        self._check_dependency("sentry_sdk", required=False)
        self._check_dependency("prometheus_client", required=False)
        self._check_dependency("psutil", required=False)
        self._check_dependency("boto3", required=False)
        self._check_dependency("azure", required=False)
        self._check_dependency("hvac", required=False)
        self._check_dependency("stripe", required=False)
        self._check_dependency("google.generativeai", required=False)
        self._check_dependency("sentence_transformers", required=False)
        self._check_dependency("transformers", required=False)
        self._check_dependency("torch", required=False)
        self._check_dependency("nltk", required=False)
        self._check_dependency("scikit-learn", required=False)
        self._check_dependency("pandas", required=False)
        self._check_dependency("openpyxl", required=False)
        self._check_dependency("pypdf", required=False)
        self._check_dependency("pymupdf", required=False)
        self._check_dependency("python-docx", required=False)
        self._check_dependency("beautifulsoup4", required=False)
        self._check_dependency("markdown", required=False)
        self._check_dependency("rank_bm25", required=False)
        self._check_dependency("langdetect", required=False)
        self._check_dependency("email_validator", required=False)
        self._check_dependency("aiohttp", required=False)
        self._check_dependency("aiofiles", required=False)
        self._check_dependency("python-multipart", required=False)
        self._check_dependency("python-jose", required=False)
        self._check_dependency("passlib", required=False)
        self._check_dependency("cryptography", required=False)
        self._check_dependency("pyotp", required=False)
        self._check_dependency("qrcode", required=False)
        self._check_dependency("schedule", required=False)
        self._check_dependency("rq", required=False)
        self._check_dependency("structlog", required=False)
        self._check_dependency("pydantic", required=False)
        self._check_dependency("pydantic_settings", required=False)
        self._check_dependency("python-dotenv", required=False)
        self._check_dependency("httpx", required=False)
    
    def _check_dependency(
        self, 
        module_name: str, 
        required: bool = False, 
        fallback_module: Optional[str] = None
    ):
        """Check if a dependency is available"""
        try:
            # Try to import the module
            module = importlib.import_module(module_name)
            
            # Get version if available
            version = None
            if hasattr(module, '__version__'):
                version = module.__version__
            elif hasattr(module, 'version'):
                version = module.version
            
            # Check if fallback is available
            fallback_available = False
            if fallback_module:
                try:
                    importlib.import_module(fallback_module)
                    fallback_available = True
                except ImportError:
                    pass
            
            self.dependencies[module_name] = DependencyInfo(
                name=module_name,
                required=required,
                available=True,
                version=version,
                fallback_available=fallback_available
            )
            
            logger.debug(f"Dependency {module_name} is available (version: {version})")
            
        except ImportError as e:
            error_message = str(e)
            
            # Check if fallback is available
            fallback_available = False
            if fallback_module:
                try:
                    importlib.import_module(fallback_module)
                    fallback_available = True
                except ImportError:
                    pass
            
            self.dependencies[module_name] = DependencyInfo(
                name=module_name,
                required=required,
                available=False,
                fallback_available=fallback_available,
                error_message=error_message
            )
            
            if required:
                logger.error(f"Required dependency {module_name} is not available: {error_message}")
            else:
                logger.warning(f"Optional dependency {module_name} is not available: {error_message}")
                if fallback_available:
                    logger.info(f"Fallback module {fallback_module} is available for {module_name}")
    
    def is_available(self, module_name: str) -> bool:
        """Check if a dependency is available"""
        return self.dependencies.get(module_name, DependencyInfo(module_name, False, False)).available
    
    def has_fallback(self, module_name: str) -> bool:
        """Check if a dependency has a fallback available"""
        return self.dependencies.get(module_name, DependencyInfo(module_name, False, False)).fallback_available
    
    def get_version(self, module_name: str) -> Optional[str]:
        """Get version of a dependency"""
        return self.dependencies.get(module_name, DependencyInfo(module_name, False, False)).version
    
    def get_missing_required(self) -> List[str]:
        """Get list of missing required dependencies"""
        return [
            name for name, info in self.dependencies.items()
            if info.required and not info.available
        ]
    
    def get_missing_optional(self) -> List[str]:
        """Get list of missing optional dependencies"""
        return [
            name for name, info in self.dependencies.items()
            if not info.required and not info.available
        ]
    
    def get_available_optional(self) -> List[str]:
        """Get list of available optional dependencies"""
        return [
            name for name, info in self.dependencies.items()
            if not info.required and info.available
        ]
    
    def get_dependency_report(self) -> Dict[str, Any]:
        """Get comprehensive dependency report"""
        required_missing = self.get_missing_required()
        optional_missing = self.get_missing_optional()
        optional_available = self.get_available_optional()
        
        # Convert dependencies to JSON-serializable format
        dependencies_dict = {}
        for name, info in self.dependencies.items():
            dependencies_dict[name] = {
                "required": info.required,
                "available": info.available,
                "version": str(info.version) if info.version is not None else None,
                "fallback_available": info.fallback_available,
                "error": str(info.error_message) if info.error_message is not None else None
            }
        
        return {
            "status": "healthy" if not required_missing else "unhealthy",
            "required_dependencies": {
                "total": len([d for d in self.dependencies.values() if d.required]),
                "available": len([d for d in self.dependencies.values() if d.required and d.available]),
                "missing": required_missing
            },
            "optional_dependencies": {
                "total": len([d for d in self.dependencies.values() if not d.required]),
                "available": optional_available,
                "missing": optional_missing
            },
            "dependencies": dependencies_dict
        }
    
    def log_dependency_status(self):
        """Log current dependency status"""
        if _is_fast_startup():
            missing = self.get_missing_required()
            if missing:
                logger.error("Some required dependencies are missing", missing=missing)
            else:
                logger.info("All required dependencies are available (fast startup mode)")
            return
        report = self.get_dependency_report()
        
        if report["status"] == "unhealthy":
            logger.error("Some required dependencies are missing", missing=report["required_dependencies"]["missing"])
        else:
            logger.info("All required dependencies are available")
        
        if report["optional_dependencies"]["available"]:
            logger.info("Optional dependencies available", available=report["optional_dependencies"]["available"])
        
        if report["optional_dependencies"]["missing"]:
            logger.warning("Some optional dependencies are missing", missing=report["optional_dependencies"]["missing"])


# Global dependency checker instance
dependency_checker = DependencyChecker()


def check_dependency(module_name: str) -> bool:
    """Quick check if a dependency is available"""
    return dependency_checker.is_available(module_name)


def get_dependency_info(module_name: str) -> Optional[DependencyInfo]:
    """Get detailed information about a dependency"""
    return dependency_checker.dependencies.get(module_name)


def safe_import(module_name: str, fallback_module: Optional[str] = None):
    """Safely import a module with optional fallback"""
    try:
        return importlib.import_module(module_name)
    except ImportError:
        if fallback_module:
            try:
                return importlib.import_module(fallback_module)
            except ImportError:
                pass
        return None


def get_available_dependencies() -> Dict[str, Any]:
    """Get report of all available dependencies"""
    return dependency_checker.get_dependency_report()
