#pragma once
static inline SemaphoreHandle_t xSemaphoreCreateMutex(void){ return (void*)1; }
#define xSemaphoreTake(a,b) ((void)0)
#define xSemaphoreGive(a) ((void)0)
