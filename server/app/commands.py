"""Messages the browser may send. Everything is validated before it touches the world."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from .sim.weather import Weather
from .sim.world import EmoteKind, Expression, World

Coord = Annotated[float, Field(ge=-50, le=50, allow_inf_nan=False)]
Unit = Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]


class _Cmd(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WalkTo(_Cmd):
    type: Literal["walk_to"]
    x: Coord
    z: Coord


class Visit(_Cmd):
    type: Literal["visit"]
    id: Annotated[str, Field(min_length=1, max_length=64)]


class Drive(_Cmd):
    type: Literal["drive"]
    forward: Unit
    turn: Unit
    run: bool = False


class PlayEmote(_Cmd):
    type: Literal["emote"]
    kind: EmoteKind


class ShowExpression(_Cmd):
    type: Literal["expression"]
    expression: Expression
    seconds: Annotated[float, Field(gt=0, le=60, allow_inf_nan=False)] = 4.0


class SetTimeScale(_Cmd):
    type: Literal["set_time_scale"]
    # Game hours per real second. 1.0 = one game hour per second (60x).
    scale: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class SetTimeOfDay(_Cmd):
    type: Literal["set_time_of_day"]
    hours: Annotated[float, Field(ge=0, lt=24, allow_inf_nan=False)]


class SetWeather(_Cmd):
    type: Literal["set_weather"]
    weather: Weather
    instant: bool = False


class SetAutoWeather(_Cmd):
    type: Literal["set_auto_weather"]
    enabled: bool


class SetAutonomy(_Cmd):
    type: Literal["set_autonomy"]
    enabled: bool


Command = Annotated[
    WalkTo
    | Visit
    | Drive
    | PlayEmote
    | ShowExpression
    | SetTimeScale
    | SetTimeOfDay
    | SetWeather
    | SetAutoWeather
    | SetAutonomy,
    Field(discriminator="type"),
]

command_adapter: TypeAdapter[Command] = TypeAdapter(Command)


def apply(world: World, cmd: Command) -> str | None:
    """Apply a validated command. Returns an error message, or None on success."""
    match cmd:
        case WalkTo(x=x, z=z):
            world.walk_to(x, z)
        case Visit(id=object_id):
            if not world.visit(object_id):
                return f"no such object: {object_id}"
        case Drive(forward=f, turn=t, run=r):
            world.set_drive(f, t, r)
        case PlayEmote(kind=k):
            world.play_emote(k)
        case ShowExpression(expression=e, seconds=s):
            world.show_expression(e, s)
        case SetTimeScale(scale=s):
            world.time_scale = s
        case SetTimeOfDay(hours=h):
            world.time_of_day = h
        case SetWeather(weather=w, instant=i):
            world.set_weather(w, instant=i)
        case SetAutoWeather(enabled=e):
            world.auto_weather = e
        case SetAutonomy(enabled=e):
            world.set_autonomy(e)
    return None
