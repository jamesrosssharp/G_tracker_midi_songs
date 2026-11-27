//
//     G-tracker  ".sng" format.
//

#ifndef SNG_HPP
#define SNG_HPP

#include "adlib.h"

#define SONG_MAGIC 0x4B525447
               // "GTRK".

typedef long unsigned int u_long;
typedef unsigned char u_char;

#define MAX_TRACKS 11
#define MAX_TICKS  4000

// .sng is made up of many "ticks" and how the channels should be set at each
//  tick. 

typedef  struct {
   u_long magic;   // "GTRK"
   u_long length;  // length in ticks.

   u_char tracks; // usually nine.
   u_char perc; // percussion on/off.
   u_char use_gm; // use general midi bank or instruments
                  // are included.  (not implemented; only uses GM);
   u_char num_inst; // num of instruments if included.

   u_long speed; // num of 18 hz ticks in between frames.  (not tempo...) 

   u_long reserved[24]; //leave some room for improvement.
} SNG_Header_t;

typedef struct {
    u_char note;   // 0 - 11;
    u_char octave; // 0 - 7;
    u_char instr;   // 0 - 0xff;
    u_char vol;    // ??
    u_long fx;     // ??
} SNG_Voice_t;

typedef struct {
   SNG_Voice_t voices[MAX_TRACKS];
} SNG_Tick_t;


typedef struct {
    SNG_Header_t header;
    SNG_Tick_t tick[MAX_TICKS];
} SNG_t;

#endif
