import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTION = ROOT / "actions" / "kiri-maintenance"

class KiriMaintenanceContractTests(unittest.TestCase):
    def test_action_exposes_safe_configurable_threshold_and_age(self):
        action = (ACTION / "action.yml").read_text(encoding="utf-8")
        self.assertIn("forge-cache-limit-gb:", action)
        self.assertIn("default: '20'", action)
        self.assertIn("docker-stale-after:", action)
        self.assertIn("default: 24h", action)

    def test_docker_cleanup_preserves_volumes_and_running_containers(self):
        script = (ACTION / "maintenance.ps1").read_text(encoding="utf-8")
        self.assertIn("container prune --force --filter", script)
        self.assertIn("image prune --all --force", script)
        self.assertIn("builder prune --all --force --filter", script)
        self.assertNotIn("system prune", script)
        self.assertNotIn("volume prune", script)
        self.assertNotIn("docker rm", script)

    def test_forge_cache_is_fully_pruned_only_when_reported_cache_exceeds_limit(self):
        script = (ACTION / "maintenance.ps1").read_text(encoding="utf-8")
        self.assertIn("cacheMatch", script)
        self.assertIn("if ($cacheGb -gt $cacheLimitGb)", script)
        self.assertIn("prune -a", script)
        self.assertIn("cache size could not be parsed; keeping its cache", script)

    def test_kiri_virtual_disk_reclaim_runs_after_pruning(self):
        script = (ACTION / "maintenance.ps1").read_text(encoding="utf-8")
        self.assertIn("storage reclaim", script)
        self.assertLess(script.index("prune -a"), script.index("storage reclaim"))

if __name__ == "__main__":
    unittest.main()
