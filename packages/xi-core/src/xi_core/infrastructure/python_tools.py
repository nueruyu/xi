def package_trust_environment(ca_file: str) -> dict[str, str]:
    """Configure pip and uv for guest HTTPS package downloads."""
    return {"PIP_CERT": ca_file, "UV_SYSTEM_CERTS": "true"}
