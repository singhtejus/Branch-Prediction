#include <stdio.h>
#include <string.h>
#include "predictor.h"

const char *studentName = "NAME";
const char *studentID = "PID";
const char *email = "EMAIL";
const char *bpName[] = {"Static", "Gshare", "Tournament", "Custom"};

int ghistoryBits;
int lhistoryBits;
int pcIndexBits;
int bpType;
int verbose;

static uint32_t globalHistory, globalMask, localMask, pcMask;
static uint8_t *globalCounters, *localCounters, *choiceCounters;
static uint32_t *localHistories;

enum { GLOBAL_BANKS = 6, LOCAL_BANKS = 2, LOCAL_SLOTS = 512 };
static const unsigned globalLengths[] = {0, 4, 9, 16, 28, 48};
static const unsigned localLengths[] = {6, 12};

/* Logical storage: 6*2048*4 + 2*1024*4 + 512*12 + 48 = 63536 bits.
   Each signed counter ranges from -8 to 7. */
static int8_t customGlobal[GLOBAL_BANKS][2048];
static int8_t customLocal[LOCAL_BANKS][1024];
static uint16_t customHistories[LOCAL_SLOTS];
static uint64_t customHistory;

static uint32_t history_mask(int bits)
{
  if (bits < 0 || bits > 31) {
    fprintf(stderr, "History and index widths must be between 0 and 31.\n");
    exit(EXIT_FAILURE);
  }
  return (UINT32_C(1) << bits) - 1;
}

static void *table(size_t count, size_t width, int initial)
{
  void *data = malloc(count * width);
  if (!data) {
    perror("malloc");
    exit(EXIT_FAILURE);
  }
  return memset(data, initial, count * width);
}

static void train_counter(uint8_t *counter, uint8_t taken)
{
  if (taken && *counter < ST)
    ++*counter;
  if (!taken && *counter > SN)
    --*counter;
}

static uint32_t hash_history(uint32_t pc, uint64_t history, unsigned length)
{
  history &= (UINT64_C(1) << length) - 1;
  /* Mix both halves of the history and the PC before indexing a table. */
  uint32_t index = pc ^ (uint32_t)history ^ (uint32_t)(history >> 32);
  index ^= index >> 16;
  index *= UINT32_C(0x7feb352d);
  return index ^ (index >> 16);
}

static int custom_score(uint32_t pc, int8_t *counters[])
{
  uint16_t local = customHistories[pc % LOCAL_SLOTS];
  int score = 0;
  for (unsigned i = 0; i < GLOBAL_BANKS; ++i) {
    uint32_t index = hash_history(pc, customHistory, globalLengths[i]) % 2048;
    counters[i] = &customGlobal[i][index];
    score += *counters[i];
  }
  for (unsigned i = 0; i < LOCAL_BANKS; ++i) {
    uint32_t index = hash_history(pc, local, localLengths[i]) % 1024;
    counters[GLOBAL_BANKS + i] = &customLocal[i][index];
    score += *counters[GLOBAL_BANKS + i];
  }
  return score;
}

void init_predictor(void)
{
  free(globalCounters);
  free(localCounters);
  free(choiceCounters);
  free(localHistories);
  globalCounters = localCounters = choiceCounters = NULL;
  localHistories = NULL;
  globalHistory = 0;

  if (bpType == GSHARE || bpType == TOURNAMENT) {
    globalMask = history_mask(ghistoryBits);
    globalCounters = table((size_t)globalMask + 1, 1, WN);
  }
  if (bpType == TOURNAMENT) {
    localMask = history_mask(lhistoryBits);
    pcMask = history_mask(pcIndexBits);
    localCounters = table((size_t)localMask + 1, 1, WN);
    choiceCounters = table((size_t)globalMask + 1, 1, WT);
    localHistories = table((size_t)pcMask + 1, sizeof(*localHistories), 0);
  }
  if (bpType == CUSTOM) {
    memset(customGlobal, 0, sizeof(customGlobal));
    memset(customLocal, 0, sizeof(customLocal));
    memset(customHistories, 0, sizeof(customHistories));
    customHistory = 0;
  }
}

uint8_t make_prediction(uint32_t pc)
{
  switch (bpType) {
    case STATIC:
      return TAKEN;
    case GSHARE:
      return globalCounters[(pc ^ globalHistory) & globalMask] >= WT;
    case TOURNAMENT:
      if (choiceCounters[globalHistory] >= WT)
        return globalCounters[globalHistory] >= WT;
      return localCounters[localHistories[pc & pcMask]] >= WT;
    case CUSTOM: {
      int8_t *counters[GLOBAL_BANKS + LOCAL_BANKS];
      return custom_score(pc, counters) >= 0;
    }
  }
  return NOTTAKEN;
}

void train_predictor(uint32_t pc, uint8_t outcome)
{
  if (bpType == GSHARE) {
    train_counter(&globalCounters[(pc ^ globalHistory) & globalMask], outcome);
  } else if (bpType == TOURNAMENT) {
    uint32_t *history = &localHistories[pc & pcMask];
    uint8_t *local = &localCounters[*history];
    uint8_t *global = &globalCounters[globalHistory];
    if ((*local >= WT) != (*global >= WT))
      train_counter(&choiceCounters[globalHistory], (*global >= WT) == outcome);
    train_counter(local, outcome);
    train_counter(global, outcome);
    *history = ((*history << 1) | outcome) & localMask;
  } else if (bpType == CUSTOM) {
    int8_t *counters[GLOBAL_BANKS + LOCAL_BANKS];
    int score = custom_score(pc, counters);
    /* Train on misses and on correct predictions with a small margin. */
    if ((score >= 0) != outcome || abs(score) <= 8) {
      for (unsigned i = 0; i < GLOBAL_BANKS + LOCAL_BANKS; ++i) {
        if (outcome && *counters[i] < 7)
          ++*counters[i];
        if (!outcome && *counters[i] > -8)
          --*counters[i];
      }
    }
    uint16_t *local = &customHistories[pc % LOCAL_SLOTS];
    *local = ((*local << 1) | outcome) & 0xfff;
    customHistory = ((customHistory << 1) | outcome) & ((UINT64_C(1) << 48) - 1);
    return;
  } else {
    return;
  }
  globalHistory = ((globalHistory << 1) | outcome) & globalMask;
}
