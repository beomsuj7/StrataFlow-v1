"""
Prompt Management System

Centralized management of LLM prompts with:
- External configuration (prompts.yaml)
- Template variables
- Version control
- Prompt optimization tracking
"""
from pathlib import Path
from typing import Dict, Optional, Any, List
import yaml
from string import Template
from shared.core.logger import get_logger

logger = get_logger(__name__)


class PromptTemplate:
    """Represents a single prompt template with metadata"""
    
    def __init__(
        self,
        name: str,
        template: str,
        description: str = "",
        version: str = "1.0",
        model: str = "gpt-4",
        temperature: float = 0.7,
        max_tokens: int = 1000,
        variables: Optional[List[str]] = None,
    ):
        """
        Initialize prompt template
        
        Args:
            name: Unique prompt identifier
            template: Prompt text with ${variable} placeholders
            description: What this prompt is for
            version: Semantic versioning (e.g., "1.0", "2.1")
            model: Recommended model for this prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens in response
            variables: List of required variable names
        """
        self.name = name
        self.template = Template(template)
        self.description = description
        self.version = version
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.variables = variables or []
    
    def render(self, **kwargs) -> str:
        """
        Render template with provided variables
        
        Args:
            **kwargs: Variable values to substitute
            
        Returns:
            Rendered prompt string
            
        Raises:
            KeyError: If required variable is missing
        """
        # Check for missing required variables
        missing_vars = set(self.variables) - set(kwargs.keys())
        if missing_vars:
            raise KeyError(
                f"Missing required variables for prompt '{self.name}': {missing_vars}"
            )
        
        try:
            rendered = self.template.safe_substitute(**kwargs)
            logger.debug(f"Rendered prompt '{self.name}' with {len(kwargs)} variables")
            return rendered
        
        except Exception as e:
            logger.error(f"Failed to render prompt '{self.name}': {e}")
            raise
    
    def __repr__(self) -> str:
        return (
            f"PromptTemplate(name='{self.name}', "
            f"version='{self.version}', "
            f"model='{self.model}')"
        )


class PromptManager:
    """
    Centralized prompt management system
    
    Loads prompts from YAML file and provides template rendering.
    """
    
    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize prompt manager
        
        Args:
            config_path: Path to prompts.yaml (defaults to shared/config/prompts.yaml)
        """
        if config_path is None:
            # Default to shared/config/prompts.yaml
            config_path = Path(__file__).parent.parent.parent / "config" / "prompts.yaml"
        
        self.config_path = Path(config_path)
        self.prompts: Dict[str, PromptTemplate] = {}
        
        self._load_prompts()
    
    def _load_prompts(self):
        """Load prompts from YAML configuration file"""
        if not self.config_path.exists():
            logger.warning(
                f"Prompts config file not found: {self.config_path}. "
                f"Creating default configuration."
            )
            self._create_default_config()
        
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            
            if not config or 'prompts' not in config:
                logger.error("Invalid prompts.yaml: missing 'prompts' key")
                return
            
            for prompt_data in config['prompts']:
                template = PromptTemplate(
                    name=prompt_data['name'],
                    template=prompt_data['template'],
                    description=prompt_data.get('description', ''),
                    version=prompt_data.get('version', '1.0'),
                    model=prompt_data.get('model', 'gpt-4'),
                    temperature=prompt_data.get('temperature', 0.7),
                    max_tokens=prompt_data.get('max_tokens', 1000),
                    variables=prompt_data.get('variables', []),
                )
                
                self.prompts[template.name] = template
            
            logger.info(f"[OK] Loaded {len(self.prompts)} prompts from {self.config_path}")
        
        except Exception as e:
            logger.error(f"Failed to load prompts: {e}", exc_info=True)
    
    def get_prompt(self, name: str) -> Optional[PromptTemplate]:
        """
        Get prompt template by name
        
        Args:
            name: Prompt identifier
            
        Returns:
            PromptTemplate or None if not found
        """
        if name not in self.prompts:
            logger.error(f"Prompt '{name}' not found. Available: {list(self.prompts.keys())}")
            return None
        
        return self.prompts[name]
    
    def render(self, name: str, **kwargs) -> Optional[str]:
        """
        Render prompt with variables
        
        Args:
            name: Prompt identifier
            **kwargs: Template variables
            
        Returns:
            Rendered prompt string or None if prompt not found
        """
        prompt = self.get_prompt(name)
        if not prompt:
            return None
        
        return prompt.render(**kwargs)
    
    def list_prompts(self) -> List[Dict[str, Any]]:
        """
        List all available prompts with metadata
        
        Returns:
            List of prompt metadata dicts
        """
        return [
            {
                "name": p.name,
                "description": p.description,
                "version": p.version,
                "model": p.model,
                "variables": p.variables,
            }
            for p in self.prompts.values()
        ]
    
    def reload(self):
        """Reload prompts from configuration file"""
        logger.info("Reloading prompts from configuration...")
        self.prompts.clear()
        self._load_prompts()
    
    def _create_default_config(self):
        """Create default prompts.yaml if it doesn't exist"""
        default_config = {
            "prompts": [
                {
                    "name": "earnings_summary",
                    "description": "Summarize earnings call transcript",
                    "version": "1.0",
                    "model": "gpt-4",
                    "temperature": 0.3,
                    "max_tokens": 1000,
                    "variables": ["company", "quarter", "year", "transcript"],
                    "template": """Analyze the following earnings call transcript for ${company} (Q${quarter} ${year}).

Provide a structured summary including:
1. Key Financial Metrics (Revenue, EPS, Margins)
2. Management Guidance & Outlook
3. Notable Business Highlights
4. Risks & Concerns Mentioned
5. Analyst Sentiment

Transcript:
${transcript}

Be concise and focus on material information for investors."""
                },
                {
                    "name": "news_sentiment",
                    "description": "Analyze news sentiment for a stock",
                    "version": "1.0",
                    "model": "gpt-3.5-turbo",
                    "temperature": 0.2,
                    "max_tokens": 200,
                    "variables": ["symbol", "company", "title", "content"],
                    "template": """Analyze the sentiment of this news article about ${company} (${symbol}).

Title: ${title}
Content: ${content}

Respond with JSON:
{
  "sentiment": "positive" | "negative" | "neutral",
  "score": <-1.0 to 1.0>,
  "reasoning": "<brief explanation>",
  "impact": "high" | "medium" | "low"
}"""
                },
                {
                    "name": "trade_explanation",
                    "description": "Generate natural language explanation for a trade",
                    "version": "1.0",
                    "model": "gpt-3.5-turbo",
                    "temperature": 0.5,
                    "max_tokens": 300,
                    "variables": ["symbol", "side", "quantity", "price", "strategy", "indicators"],
                    "template": """Generate a concise explanation for this trade:

Stock: ${symbol}
Action: ${side} ${quantity} shares at ${price}
Strategy: ${strategy}
Technical Indicators: ${indicators}

Explain in 2-3 sentences why this trade was made, focusing on the technical/strategic rationale."""
                },
                {
                    "name": "daily_briefing",
                    "description": "Generate morning market briefing",
                    "version": "1.0",
                    "model": "gpt-4",
                    "temperature": 0.4,
                    "max_tokens": 2000,
                    "variables": ["date", "market_summary", "top_news", "portfolio_status"],
                    "template": """Generate a morning market briefing for ${date}.

## Market Overview
${market_summary}

## Top News
${top_news}

## Portfolio Status
${portfolio_status}

Provide:
1. Key Market Drivers Today
2. Stocks to Watch
3. Risk Events
4. Recommended Actions

Keep it concise and actionable."""
                },
                {
                    "name": "anomaly_alert",
                    "description": "Describe detected anomaly in plain language",
                    "version": "1.0",
                    "model": "gpt-3.5-turbo",
                    "temperature": 0.3,
                    "max_tokens": 200,
                    "variables": ["symbol", "anomaly_type", "value", "baseline", "deviation"],
                    "template": """An anomaly was detected in ${symbol}:

Type: ${anomaly_type}
Current Value: ${value}
Baseline/Average: ${baseline}
Deviation: ${deviation} standard deviations

Explain what this means for traders in simple terms (1-2 sentences)."""
                },
            ]
        }
        
        # Create config directory if it doesn't exist
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Write default config
        with open(self.config_path, 'w', encoding='utf-8') as f:
            yaml.dump(default_config, f, default_flow_style=False, allow_unicode=True)
        
        logger.info(f"[OK] Created default prompts config: {self.config_path}")


# Global prompt manager instance
_prompt_manager: Optional[PromptManager] = None


def get_prompt_manager(config_path: Optional[Path] = None) -> PromptManager:
    """
    Get global prompt manager instance (singleton)
    
    Args:
        config_path: Path to prompts.yaml (optional)
        
    Returns:
        PromptManager instance
    """
    global _prompt_manager
    
    if _prompt_manager is None:
        _prompt_manager = PromptManager(config_path)
    
    return _prompt_manager


# Convenience function
def render_prompt(name: str, **kwargs) -> Optional[str]:
    """
    Convenience function to render a prompt
    
    Args:
        name: Prompt identifier
        **kwargs: Template variables
        
    Returns:
        Rendered prompt string
    """
    manager = get_prompt_manager()
    return manager.render(name, **kwargs)
