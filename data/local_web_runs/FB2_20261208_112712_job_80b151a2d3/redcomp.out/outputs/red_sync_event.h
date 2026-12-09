/***********************************************************/
/*                                                         */
/*             Red22 sync events helper method             */
/*                                                         */
/***********************************************************/

#ifndef RED22_SYNC_EVENT_H
#define RED22_SYNC_EVENT_H

#include "profpga_acm.h"
#include "profpga_error.h"

#include <string.h>
#include <stdio.h>
#include <unistd.h>

#define RST_1 73
#define RST_0 72

#define COMP(reset) strcmp(resetName, reset) == 0

profpga_error_t red_sync_event(profpga_handle_t* profpga,
        const char* resetName,
        uint32_t value) {
    if (profpga == NULL) {
        return E_PROFPGA_MISSING_HANDLE;
    }

    uint16_t mbIdx = PROFPGA_MB1;
    uint8_t clock = 1;
    uint8_t event = EVENTID_NULL;

    if (COMP("sleep")) {
        int ret = usleep(1000*value);
        return ret?E_PROFPGA_WRONG_PARAMETER:E_PROFPGA_OK;
    } else {
        if ((value != 0) && (value != 1)) {
            fprintf(stderr, "Incorrect reset value %d for signal '%s'\n", value, resetName);
            return E_PROFPGA_WRONG_PARAMETER;
        }

        if (COMP("RST")) {
            mbIdx = PROFPGA_MB1;
            clock = 1;
            event = RST_0 + value;
        } else {
            fprintf(stderr, "Unknown reset signal '%s'\n", resetName);
            return E_PROFPGA_WRONG_PARAMETER;
        }

        return profpga_acm_sync_event(profpga, mbIdx, clock, event);
    }
}

#undef COMP

#endif // RED22_SYNC_EVENT_H
