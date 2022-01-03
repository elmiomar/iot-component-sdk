"""Time management for simulation."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone, timedelta
from typing import Callable, Any

from pydantic import BaseModel


class SimulationClock:
    """
    A clock that can run at different speeds for simulation.

    Supports:
    - Real-time (1x speed)
    - Accelerated time (10x, 100x, etc.)
    - Paused state
    - Manual time stepping
    """

    def __init__(self, time_scale: float = 1.0) -> None:
        """
        Initialize the simulation clock.

        Args:
            time_scale: Time multiplier (1.0 = real-time, 10.0 = 10x speed)
        """
        self._time_scale = time_scale
        self._start_real_time: float = time.time()
        self._start_sim_time: float = 0.0
        self._paused = False
        self._pause_time: float = 0.0
        self._accumulated_pause: float = 0.0

    @property
    def time_scale(self) -> float:
        """Get the current time scale."""
        return self._time_scale

    @time_scale.setter
    def time_scale(self, value: float) -> None:
        """Set the time scale."""
        if value <= 0:
            raise ValueError("Time scale must be positive")
        # Preserve current simulation time when changing scale
        current = self.elapsed_sim_time
        self._start_real_time = time.time()
        self._start_sim_time = current
        self._accumulated_pause = 0.0
        self._time_scale = value

    @property
    def is_paused(self) -> bool:
        """Check if the clock is paused."""
        return self._paused

    @property
    def elapsed_real_time(self) -> float:
        """Get elapsed real time in seconds."""
        if self._paused:
            return self._pause_time - self._start_real_time - self._accumulated_pause
        return time.time() - self._start_real_time - self._accumulated_pause

    @property
    def elapsed_sim_time(self) -> float:
        """Get elapsed simulation time in seconds."""
        return self._start_sim_time + (self.elapsed_real_time * self._time_scale)

    @property
    def now(self) -> datetime:
        """Get the current simulation time as a datetime."""
        return datetime.now(timezone.utc) + timedelta(
            seconds=self.elapsed_sim_time - self.elapsed_real_time
        )

    def pause(self) -> None:
        """Pause the clock."""
        if not self._paused:
            self._paused = True
            self._pause_time = time.time()

    def resume(self) -> None:
        """Resume the clock."""
        if self._paused:
            self._accumulated_pause += time.time() - self._pause_time
            self._paused = False

    def reset(self) -> None:
        """Reset the clock to zero."""
        self._start_real_time = time.time()
        self._start_sim_time = 0.0
        self._paused = False
        self._accumulated_pause = 0.0

    def advance(self, seconds: float) -> None:
        """
        Manually advance simulation time.

        Args:
            seconds: Simulation seconds to advance.
        """
        self._start_sim_time += seconds

    async def sleep(self, sim_seconds: float) -> None:
        """
        Sleep for a given number of simulation seconds.

        In accelerated time, this will sleep for less real time.

        Args:
            sim_seconds: Simulation seconds to sleep.
        """
        if self._paused:
            # Wait until unpaused
            while self._paused:
                await asyncio.sleep(0.1)

        real_seconds = sim_seconds / self._time_scale
        await asyncio.sleep(real_seconds)


class TimeManager:
    """
    Manages time for the simulation system.

    Provides:
    - Simulation clock with adjustable speed
    - Scheduled callbacks at simulation times
    - Time-based events
    """

    def __init__(self, time_scale: float = 1.0) -> None:
        """
        Initialize the time manager.

        Args:
            time_scale: Initial time scale.
        """
        self._clock = SimulationClock(time_scale)
        self._scheduled: list[tuple[float, Callable[[], Any]]] = []
        self._running = False
        self._tick_callbacks: list[Callable[[float], Any]] = []

    @property
    def clock(self) -> SimulationClock:
        """Get the simulation clock."""
        return self._clock

    @property
    def time_scale(self) -> float:
        """Get the current time scale."""
        return self._clock.time_scale

    @time_scale.setter
    def time_scale(self, value: float) -> None:
        """Set the time scale."""
        self._clock.time_scale = value

    @property
    def elapsed(self) -> float:
        """Get elapsed simulation time."""
        return self._clock.elapsed_sim_time

    @property
    def now(self) -> datetime:
        """Get current simulation datetime."""
        return self._clock.now

    def pause(self) -> None:
        """Pause simulation time."""
        self._clock.pause()

    def resume(self) -> None:
        """Resume simulation time."""
        self._clock.resume()

    def reset(self) -> None:
        """Reset simulation time."""
        self._clock.reset()
        self._scheduled.clear()

    def schedule(self, sim_time: float, callback: Callable[[], Any]) -> None:
        """
        Schedule a callback at a specific simulation time.

        Args:
            sim_time: Simulation time (seconds from start) to run callback.
            callback: Function to call.
        """
        self._scheduled.append((sim_time, callback))
        self._scheduled.sort(key=lambda x: x[0])

    def schedule_after(self, delay: float, callback: Callable[[], Any]) -> None:
        """
        Schedule a callback after a delay.

        Args:
            delay: Simulation seconds from now.
            callback: Function to call.
        """
        self.schedule(self.elapsed + delay, callback)

    def on_tick(self, callback: Callable[[float], Any]) -> None:
        """
        Register a callback to be called on each simulation tick.

        Args:
            callback: Function taking elapsed time as argument.
        """
        self._tick_callbacks.append(callback)

    async def run(self, tick_interval: float = 0.1) -> None:
        """
        Run the time manager, processing scheduled events.

        Args:
            tick_interval: Simulation seconds between ticks.
        """
        self._running = True

        while self._running:
            if self._clock.is_paused:
                await asyncio.sleep(0.1)
                continue

            current_time = self.elapsed

            # Process scheduled callbacks
            while self._scheduled and self._scheduled[0][0] <= current_time:
                _, callback = self._scheduled.pop(0)
                try:
                    result = callback()
                    if asyncio.iscoroutine(result):
                        await result
                except Exception:
                    pass  # Log but don't fail

            # Call tick callbacks
            for callback in self._tick_callbacks:
                try:
                    result = callback(current_time)
                    if asyncio.iscoroutine(result):
                        await result
                except Exception:
                    pass

            await self._clock.sleep(tick_interval)

    def stop(self) -> None:
        """Stop the time manager."""
        self._running = False

    async def sleep(self, sim_seconds: float) -> None:
        """Sleep for simulation seconds."""
        await self._clock.sleep(sim_seconds)
