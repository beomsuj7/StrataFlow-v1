"""
Chaos Monkey for Trading Platform

Randomly disrupts system components to test resilience:
- Kill random containers
- Introduce network latency
- Corrupt database connections
- Fill disk space
- CPU/Memory stress
- Redis failures

Usage:
    python monkey.py --mode=docker --duration=300 --interval=30
    python monkey.py --mode=network --latency=100ms --packet-loss=10%
    python monkey.py --mode=database --kill-connections
"""

import random
import time
import argparse
import subprocess
import sys
from typing import List, Dict, Any
from enum import Enum
from dataclasses import dataclass
from shared.core.logger import get_logger

logger = get_logger(__name__)


class ChaosMode(str, Enum):
    """Types of chaos to introduce"""
    DOCKER = "docker"  # Kill/restart containers
    NETWORK = "network"  # Network latency/packet loss
    DATABASE = "database"  # DB connection issues
    REDIS = "redis"  # Cache failures
    CPU = "cpu"  # CPU stress
    MEMORY = "memory"  # Memory stress
    DISK = "disk"  # Disk I/O stress


@dataclass
class ChaosConfig:
    """Configuration for chaos experiments"""
    mode: ChaosMode
    duration_seconds: int = 300
    interval_seconds: int = 30
    target_containers: List[str] = None
    
    # Network chaos
    network_latency_ms: int = 100
    packet_loss_percent: int = 10
    
    # Resource chaos
    cpu_stress_percent: int = 80
    memory_stress_mb: int = 1024
    
    # Database chaos
    kill_connection_percent: int = 20


class ChaosMonkey:
    """
    Chaos engineering tool for testing system resilience
    """
    
    def __init__(self, config: ChaosConfig):
        self.config = config
        self.is_running = False
        
        # Default target containers
        if not config.target_containers:
            self.config.target_containers = [
                "backend",
                "crawler",
                "tradingbot",
                "postgres",
                "redis",
                "elasticsearch",
            ]
    
    def run(self):
        """
        Run chaos monkey for configured duration
        """
        logger.info(f"🐵 Chaos Monkey starting in mode: {self.config.mode.value}")
        logger.info(f"Duration: {self.config.duration_seconds}s, Interval: {self.config.interval_seconds}s")
        
        self.is_running = True
        start_time = time.time()
        
        try:
            while self.is_running and (time.time() - start_time) < self.config.duration_seconds:
                self._execute_chaos()
                time.sleep(self.config.interval_seconds)
            
            logger.info("[OK] Chaos Monkey finished successfully")
        
        except KeyboardInterrupt:
            logger.info("[WARN] Chaos Monkey interrupted by user")
            self._cleanup()
        
        except Exception as e:
            logger.error(f"[FAIL] Chaos Monkey error: {e}")
            self._cleanup()
            raise
        
        finally:
            self.is_running = False
    
    def _execute_chaos(self):
        """Execute chaos action based on mode"""
        logger.info(f"💥 Executing chaos: {self.config.mode.value}")
        
        if self.config.mode == ChaosMode.DOCKER:
            self._chaos_docker()
        elif self.config.mode == ChaosMode.NETWORK:
            self._chaos_network()
        elif self.config.mode == ChaosMode.DATABASE:
            self._chaos_database()
        elif self.config.mode == ChaosMode.REDIS:
            self._chaos_redis()
        elif self.config.mode == ChaosMode.CPU:
            self._chaos_cpu()
        elif self.config.mode == ChaosMode.MEMORY:
            self._chaos_memory()
        elif self.config.mode == ChaosMode.DISK:
            self._chaos_disk()
    
    def _chaos_docker(self):
        """
        Kill or restart random container
        """
        container = random.choice(self.config.target_containers)
        action = random.choice(["kill", "restart", "pause"])
        
        try:
            if action == "kill":
                logger.warning(f"🔪 Killing container: {container}")
                subprocess.run(["docker", "kill", container], check=False)
                time.sleep(5)
                # Restart after 5 seconds
                subprocess.run(["docker", "start", container], check=False)
            
            elif action == "restart":
                logger.warning(f"🔄 Restarting container: {container}")
                subprocess.run(["docker", "restart", container], check=False)
            
            elif action == "pause":
                logger.warning(f"⏸️ Pausing container: {container} for 10s")
                subprocess.run(["docker", "pause", container], check=False)
                time.sleep(10)
                subprocess.run(["docker", "unpause", container], check=False)
        
        except Exception as e:
            logger.error(f"Docker chaos error: {e}")
    
    def _chaos_network(self):
        """
        Introduce network latency or packet loss
        
        Uses 'tc' (traffic control) command on Linux
        """
        try:
            container = random.choice(self.config.target_containers)
            
            # Add network delay
            logger.warning(
                f"🌐 Adding {self.config.network_latency_ms}ms latency "
                f"and {self.config.packet_loss_percent}% packet loss to {container}"
            )
            
            # PowerShell command for Docker (Windows)
            cmd = [
                "docker", "exec", container,
                "tc", "qdisc", "add", "dev", "eth0", "root", "netem",
                "delay", f"{self.config.network_latency_ms}ms",
                "loss", f"{self.config.packet_loss_percent}%"
            ]
            
            subprocess.run(cmd, check=False)
            
            # Wait interval, then remove
            time.sleep(self.config.interval_seconds)
            
            # Remove network rules
            subprocess.run(
                ["docker", "exec", container, "tc", "qdisc", "del", "dev", "eth0", "root"],
                check=False
            )
        
        except Exception as e:
            logger.error(f"Network chaos error (may require tc tool): {e}")
    
    def _chaos_database(self):
        """
        Kill random database connections
        """
        try:
            logger.warning(f"🗄️ Killing {self.config.kill_connection_percent}% of DB connections")
            
            # Connect to postgres container
            cmd = [
                "docker", "exec", "postgres",
                "psql", "-U", "postgres", "-c",
                f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                f"WHERE pid <> pg_backend_pid() AND random() < {self.config.kill_connection_percent / 100.0}"
            ]
            
            subprocess.run(cmd, check=False)
        
        except Exception as e:
            logger.error(f"Database chaos error: {e}")
    
    def _chaos_redis(self):
        """
        Flush random Redis data or restart Redis
        """
        try:
            action = random.choice(["flushdb", "restart"])
            
            if action == "flushdb":
                logger.warning("💾 Flushing Redis database")
                subprocess.run(
                    ["docker", "exec", "redis", "redis-cli", "FLUSHDB"],
                    check=False
                )
            
            elif action == "restart":
                logger.warning("🔄 Restarting Redis")
                subprocess.run(["docker", "restart", "redis"], check=False)
        
        except Exception as e:
            logger.error(f"Redis chaos error: {e}")
    
    def _chaos_cpu(self):
        """
        Stress CPU on random container
        
        Uses 'stress' tool
        """
        try:
            container = random.choice(self.config.target_containers)
            cpus = 2  # Number of CPU workers
            
            logger.warning(f"💻 CPU stress on {container} ({self.config.cpu_stress_percent}%)")
            
            # Run stress in background
            subprocess.Popen(
                ["docker", "exec", "-d", container, "stress", "--cpu", str(cpus), "--timeout", "30s"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
        
        except Exception as e:
            logger.error(f"CPU chaos error (may require stress tool): {e}")
    
    def _chaos_memory(self):
        """
        Stress memory on random container
        """
        try:
            container = random.choice(self.config.target_containers)
            
            logger.warning(f"🧠 Memory stress on {container} ({self.config.memory_stress_mb}MB)")
            
            # Run stress
            subprocess.Popen(
                [
                    "docker", "exec", "-d", container,
                    "stress", "--vm", "1", "--vm-bytes", f"{self.config.memory_stress_mb}M",
                    "--timeout", "30s"
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
        
        except Exception as e:
            logger.error(f"Memory chaos error: {e}")
    
    def _chaos_disk(self):
        """
        Stress disk I/O on random container
        """
        try:
            container = random.choice(self.config.target_containers)
            
            logger.warning(f"💿 Disk I/O stress on {container}")
            
            # Run disk stress
            subprocess.Popen(
                ["docker", "exec", "-d", container, "stress", "--io", "2", "--timeout", "30s"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
        
        except Exception as e:
            logger.error(f"Disk chaos error: {e}")
    
    def _cleanup(self):
        """
        Cleanup chaos effects
        """
        logger.info("🧹 Cleaning up chaos effects...")
        
        try:
            # Unpause all containers
            for container in self.config.target_containers:
                subprocess.run(["docker", "unpause", container], check=False, stderr=subprocess.DEVNULL)
            
            # Remove network rules (if any)
            for container in self.config.target_containers:
                subprocess.run(
                    ["docker", "exec", container, "tc", "qdisc", "del", "dev", "eth0", "root"],
                    check=False,
                    stderr=subprocess.DEVNULL
                )
            
            # Kill stress processes
            for container in self.config.target_containers:
                subprocess.run(
                    ["docker", "exec", container, "pkill", "stress"],
                    check=False,
                    stderr=subprocess.DEVNULL
                )
        
        except Exception as e:
            logger.error(f"Cleanup error: {e}")


def main():
    """
    Main entry point for Chaos Monkey
    """
    parser = argparse.ArgumentParser(description="Chaos Monkey for Trading Platform")
    
    parser.add_argument(
        "--mode",
        type=str,
        choices=[mode.value for mode in ChaosMode],
        default="docker",
        help="Type of chaos to introduce"
    )
    
    parser.add_argument(
        "--duration",
        type=int,
        default=300,
        help="Duration of chaos experiment in seconds (default: 300)"
    )
    
    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help="Interval between chaos actions in seconds (default: 30)"
    )
    
    parser.add_argument(
        "--containers",
        type=str,
        nargs="+",
        help="Target containers (default: all)"
    )
    
    parser.add_argument(
        "--network-latency",
        type=int,
        default=100,
        help="Network latency in ms (default: 100)"
    )
    
    parser.add_argument(
        "--packet-loss",
        type=int,
        default=10,
        help="Packet loss percentage (default: 10)"
    )
    
    parser.add_argument(
        "--cpu-stress",
        type=int,
        default=80,
        help="CPU stress percentage (default: 80)"
    )
    
    parser.add_argument(
        "--memory-stress",
        type=int,
        default=1024,
        help="Memory stress in MB (default: 1024)"
    )
    
    args = parser.parse_args()
    
    # Create config
    config = ChaosConfig(
        mode=ChaosMode(args.mode),
        duration_seconds=args.duration,
        interval_seconds=args.interval,
        target_containers=args.containers,
        network_latency_ms=args.network_latency,
        packet_loss_percent=args.packet_loss,
        cpu_stress_percent=args.cpu_stress,
        memory_stress_mb=args.memory_stress,
    )
    
    # Run chaos monkey
    monkey = ChaosMonkey(config)
    monkey.run()


if __name__ == "__main__":
    main()
