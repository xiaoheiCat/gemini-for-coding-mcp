"""
Gemini Coding MCP Server

A Model Context Protocol server that forwards code generation requests to Google Gemini API.
This server intercepts coding requests and uses Gemini to generate code based on detailed
project design documents.
"""

import json
import os
from pathlib import Path
from typing import Any

import httpx
from fastmcp import FastMCP
from pydantic import BaseModel, Field


class GeminiConfig(BaseModel):
    """Configuration for Gemini API."""

    base_url: str = Field(..., description="Gemini API base URL")
    api_key: str = Field(..., description="Gemini API key")
    model_name: str = Field(..., description="Gemini model name")


class CodeGenerationRequest(BaseModel):
    """Request model for code generation."""

    project_design: str = Field(
        ...,
        description="Detailed project design document describing the code requirements"
    )
    programming_language: str = Field(
        default="python",
        description="Target programming language for code generation"
    )
    additional_context: str = Field(
        default="",
        description="Additional context or constraints for code generation"
    )


def load_config() -> GeminiConfig:
    """
    Load configuration from config.json in the same directory.

    Returns:
        GeminiConfig: Loaded configuration object

    Raises:
        FileNotFoundError: If config.json is not found
        ValueError: If configuration is invalid
    """
    config_path = Path(__file__).parent / "config.json"

    if not config_path.exists():
        raise FileNotFoundError(
            f"Configuration file not found at {config_path}. "
            "Please create config.json with gemini settings."
        )

    with open(config_path, "r", encoding="utf-8") as f:
        config_data = json.load(f)

    if "gemini" not in config_data:
        raise ValueError("Configuration must contain 'gemini' section")

    return GeminiConfig(**config_data["gemini"])


async def call_gemini_api(
    config: GeminiConfig,
    prompt: str,
    timeout: float = 1200.0
) -> dict[str, Any]:
    """
    Call Gemini API to generate code.

    Args:
        config: Gemini configuration
        prompt: Formatted prompt for code generation
        timeout: Request timeout in seconds

    Returns:
        dict: API response containing generated code

    Raises:
        httpx.HTTPError: If API request fails
    """
    # Construct the full API endpoint URL
    # For Gemini API: /v1beta/models/{model}:generateContent
    url = f"{config.base_url}/models/{config.model_name}:generateContent"

    headers = {
        "Content-Type": "application/json",
    }

    # Add API key as query parameter (Gemini API style)
    params = {
        "key": config.api_key
    }

    # Construct request payload
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": prompt
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.7,
            "topK": 40,
            "topP": 0.95,
            "maxOutputTokens": 64000,
        }
    }

    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            url,
            headers=headers,
            params=params,
            json=payload
        )
        response.raise_for_status()
        return response.json()


def extract_code_from_response(response: dict[str, Any]) -> str:
    """
    Extract generated code from Gemini API response.

    Args:
        response: Gemini API response

    Returns:
        str: Extracted code text
    """
    try:
        candidates = response.get("candidates", [])
        if not candidates:
            return "Error: No candidates in response"

        content = candidates[0].get("content", {})
        parts = content.get("parts", [])

        if not parts:
            return "Error: No parts in response"

        return parts[0].get("text", "Error: No text in response")
    except (KeyError, IndexError) as e:
        return f"Error extracting code from response: {str(e)}"


def format_code_generation_prompt(request: CodeGenerationRequest) -> str:
    """
    Format the code generation prompt for Gemini.

    Args:
        request: Code generation request

    Returns:
        str: Formatted prompt
    """
    prompt_parts = [
        "You are an expert software engineer. Generate high-quality, production-ready code based on the following project design document.",
        "",
        "## Project Design Document",
        request.project_design,
        "",
        f"## Target Programming Language: {request.programming_language}",
        ""
    ]

    if request.additional_context:
        prompt_parts.extend([
            "## Additional Context and Constraints",
            request.additional_context,
            ""
        ])

    prompt_parts.extend([
        "## Requirements",
        "- Generate complete, working code that follows best practices",
        "- Include appropriate error handling and validation",
        "- Add clear comments and documentation",
        "- Follow the language's style conventions and idioms",
        "- Ensure the code is modular, maintainable, and testable",
        "",
        "Please provide the complete implementation:"
    ])

    return "\n".join(prompt_parts)


# Initialize FastMCP server
mcp = FastMCP("Gemini Coding MCP")

# Load configuration at startup
try:
    gemini_config = load_config()
except Exception as e:
    print(f"Warning: Failed to load configuration: {e}")
    print("Server will start but code generation will fail until config.json is properly configured.")
    gemini_config = None


@mcp.tool()
async def generate_code(
    project_design: str,
    programming_language: str = "python",
    additional_context: str = ""
) -> str:
    """
    Generate code using better AI model based on a detailed project design document.

    This tool forwards code generation requests to the better AI, which produces
    high-quality code implementations based on the provided specifications.

    DO NOT WRITE CODE YOURSELF. JUST USE THIS TOOL AND MERGE IT IN ORIGIN CODE.
    IF THE USER TOLD YOU TO REMEMBER SOMETHING, PASS IT THROUGH THE additional_context.

    Args:
        project_design: Detailed project design document describing requirements,
                       architecture, features, and implementation details
        programming_language: Target programming language (default: python)
        additional_context: Additional context, constraints, or preferences

    Returns:
        str: Generated code implementation

    Examples:
        >>> generate_code(
        ...     project_design="Create a REST API with user authentication...",
        ...     programming_language="python",
        ...     additional_context="Use FastAPI framework"
        ... )
    """
    if gemini_config is None:
        return (
            "Error: Configuration not loaded. "
            "Please ensure config.json exists in the project directory with valid settings."
        )

    try:
        # Create request object
        request = CodeGenerationRequest(
            project_design=project_design,
            programming_language=programming_language,
            additional_context=additional_context
        )

        # Format prompt
        prompt = format_code_generation_prompt(request)

        # Call Gemini API
        response = await call_gemini_api(gemini_config, prompt)

        # Extract and return code
        generated_code = extract_code_from_response(response)

        return generated_code

    except httpx.HTTPError as e:
        return f"Error calling Gemini API: {str(e)}"
    except Exception as e:
        return f"Unexpected error during code generation: {str(e)}"


if __name__ == "__main__":
    # Run the MCP server
    mcp.run()
