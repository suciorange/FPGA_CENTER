/*
 File Name       : tbxbindings.h

 This is a machine-generated file. Please do not edit.
*/

#ifndef _tbxbindings_h_
#define _tbxbindings_h_

#include <svdpi.h>
#include "vpi_user.h"
#ifdef __cplusplus
void tbx_perform_release_impl(const char* file, int line, const char* signal_name);
#define tbx_perform_release(signal_name) tbx_perform_release_impl(__FILE__,__LINE__,signal_name)
void tbx_perform_set_impl(const char* file, int line, const char* signal_name, svBitVecVal* signal_value);
#define tbx_perform_set(signal_name,signal_value) tbx_perform_set_impl(__FILE__,__LINE__,signal_name,signal_value)
void tbx_perform_force_impl(const char* file, int line, const char* signal_name, svBitVecVal* signal_value);
#define tbx_perform_force(signal_name,signal_value) tbx_perform_force_impl(__FILE__,__LINE__,signal_name,signal_value)
void tbx_perform_get_impl(const char* file, int line, const char* signal_name, svBitVecVal* &signal_value, int& size);
#define tbx_perform_get(signal_name,signal_value,size) tbx_perform_get_impl(__FILE__,__LINE__,signal_name,signal_value,size)
bool IsLogicalChannelMapped(const char *logicalChanName);
void GetLogicalChannelListForCurrentChannel(char **&logicalChanNames,
                                            unsigned *numLogicalNames);

extern "C" {
#endif
void aowc_get_exec_time(vpiHandle obj, s_vpi_time *time_p);


#ifdef __cplusplus
}
#endif

#endif
