from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
LOCAL_IMAGES = {
    "langfuse/langfuse:3",
    "langfuse/langfuse-worker:3",
    "postgres:16-alpine",
    "clickhouse/clickhouse-server:24.8",
    "cgr.dev/chainguard/minio",
    "redis:7-alpine",
}


def test_observability_compose_uses_only_local_images_and_own_volumes() -> None:
    spec = yaml.safe_load((ROOT / "deploy/observability.compose.yaml").read_text(encoding="utf-8"))
    assert spec["name"] == "sc-observability"
    images = {s["image"] for s in spec["services"].values()}
    assert images <= LOCAL_IMAGES, images - LOCAL_IMAGES
    for service in spec["services"].values():
        for volume in service.get("volumes", []):
            assert not volume.startswith(("rastro", "/")), volume  # named volumes of this project only
    assert spec["services"]["langfuse-web"]["ports"] == ["127.0.0.1:3100:3000"]  # loopback only


def test_every_langfuse_secret_comes_from_the_env_file() -> None:
    text = (ROOT / "deploy/observability.compose.yaml").read_text(encoding="utf-8")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for key in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_ENCRYPTION_KEY", "LANGFUSE_SALT"):
        assert f"${{{key}:?" in text
        assert f"\n{key}=\n" in example  # empty in the example: init-env.sh generates it
