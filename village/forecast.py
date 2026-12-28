"""Reconcile a learned forecast with the villager's observable food budget.

All arrays here describe one step of private imagination. There is deliberately
no Village argument, random draw, choice score, or access to future events.
"""
import numpy as np

from .prediction import AGE, COLD, ENERGY, FOOD
from .world import (BUSHES, EAT, FEED, FORAGE, FOREST, GRANARY_FULL, PLANT, PUT,
                    VILLAGE, activity_rate, big, body_size, digested, mouthful)


def project_food(cfg, memory, place, option, obs, nxt):
    """Spend each meal once. Return which hypothetical turns included intake.

    The dynamics net estimates net bag changes, including uncertain finds,
    hunts, sharing and granary amounts. Bound those transfers by sources and
    space, then link bag, stomach and energy with the same units as the body.
    """
    size = body_size(cfg, obs[:, AGE] * 60)
    cap = cfg.BAG_CAPACITY
    bag = obs[:, FOOD] * cap
    berries = np.minimum(bag, obs[:, 10] * cap)
    meat = bag - berries
    space = np.maximum(0, size * cap - bag)
    keep = (1 - cfg.MEAT_SPOIL_PER_DAY) ** (1 / cfg.TICKS_PER_DAY)
    # Subtract the bag expected after passive spoilage, so a net change is
    # never counted both as a transfer and as food going bad.
    change = nxt[:, FOOD] * cap - (berries + meat * keep)
    gain = np.minimum(space, np.maximum(change, 0))
    loss = np.maximum(-change, 0)
    forage = option == FORAGE
    hunting = forage & (place == FOREST)
    # The learned change for new meat already includes the first tick of rot.
    caught = np.where(hunting, np.minimum(gain, keep * np.minimum(cfg.MEAT_PER_KILL, space)), 0)
    gathered = np.where(forage & (place == BUSHES), np.minimum(gain, cfg.BERRY_YIELD), 0)

    # No assumed harvest from new growth until ripe food is observed. A plot
    # is measured in seed equivalents, while the bag is in meals.
    plot = cfg.GARDEN_PLOT_SIZE
    growing = obs[:, 11] * plot
    ripe = obs[:, 12] * (plot * cfg.GROW_YIELD)
    harvest = np.where(forage & (place == VILLAGE),
                       np.minimum(gain, np.minimum(ripe, cfg.HARVEST_PER_TICK)), 0)
    room = np.maximum(0, plot - growing - ripe / cfg.GROW_YIELD)
    plant = np.where(option == PLANT, np.minimum(berries, np.minimum(room, cfg.PLANT_PER_TICK)), 0)
    nxt[:, 11] = (growing + plant) / plot
    nxt[:, 12] = (ripe - harvest) * (1 - cfg.CROP_SPOIL_PER_DAY / cfg.TICKS_PER_DAY) / (plot * cfg.GROW_YIELD)

    stomach = obs[:, memory.full] * (cfg.STOMACH_SIZE * size)
    eaten = np.where(option == EAT, mouthful(cfg, size, bag, stomach), 0)
    given = np.where(option == FEED, np.minimum(loss, np.minimum(bag, cfg.FEED_PER_TICK)), 0)
    used = eaten + given
    berries = berries - plant - np.maximum(0, used - meat) + gathered + harvest
    meat = np.maximum(0, meat - used)

    # PUT and TAKE have separate main options per food type. These are option
    # indices (PUT, PUT+1, PUT+2, PUT+3), not the two action-kind codes.
    if cfg.GRANARY:
        stores = np.expm1(obs[:, 15:17] * np.log1p(GRANARY_FULL))
        for kind, stock in enumerate((meat, berries)):
            stored = np.where(option == PUT + kind, np.minimum(loss, stock), 0)
            taken = np.where(option == PUT + 2 + kind, np.minimum(gain, stores[:, kind]), 0)
            stock += taken - stored
            stores[:, kind] += stored - taken
        nxt[:, 15:17] = big(stores, GRANARY_FULL)
    else:
        nxt[:, 15:17] = 0
    nxt[:, 10] = np.maximum(0, berries) / cap
    nxt[:, FOOD] = nxt[:, 10] + (meat * keep + caught) / cap

    # Use ordinary observable exertion. Pregnancy, nursing, other people's
    # actions and unexpected gifts will be observed on the next real turn.
    energy = obs[:, ENERGY] * (cfg.ENERGY_MAX * size)
    stomach += eaten
    digest = digested(cfg, size, stomach, energy)
    burn = activity_rate(cfg, option, place) * size * (1 + cfg.COLD_BURN * nxt[:, COLD])
    next_size = body_size(cfg, nxt[:, AGE] * 60)
    nxt[:, memory.full] = (stomach - digest) / (cfg.STOMACH_SIZE * next_size)
    nxt[:, ENERGY] = np.maximum(0, energy + digest - burn) / (cfg.ENERGY_MAX * next_size)
    return eaten > 0
