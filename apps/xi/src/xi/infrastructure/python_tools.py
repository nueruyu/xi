def package_trust_environment(ca_file: str) -> dict[str, str]:
    """Configure Python and Node clients for guest HTTPS package downloads."""
    return {
        "PIP_CERT": ca_file,
        "UV_SYSTEM_CERTS": "true",
        "NODE_EXTRA_CA_CERTS": ca_file,
    }
