/* adlrender in.mid bank emulator > raw s16le stereo 44100 */
#include <stdio.h>
#include <stdlib.h>
#include "adlmidi.h"
int main(int c,char**v){
  if(c<4){fprintf(stderr,"usage: %s in.mid bank emu\n",v[0]);return 2;}
  struct ADL_MIDIPlayer*p=adl_init(44100);
  if(!p) return 1;
  adl_switchEmulator(p,atoi(v[3]));
  adl_setNumChips(p,1);
  if(adl_setBank(p,atoi(v[2]))<0){fprintf(stderr,"%s\n",adl_errorInfo(p));return 1;}
  adl_setLoopEnabled(p,0);
  if(adl_openFile(p,v[1])<0){fprintf(stderr,"%s\n",adl_errorInfo(p));return 1;}
  short buf[4096];
  for(;;){int n=adl_play(p,4096,buf); if(n<=0)break; fwrite(buf,2,n,stdout);}
  /* let the last notes' release ring out */
  adl_panic(p);
  for(int i=0;i<44100*2*2/4096;i++){adl_generate(p,4096,buf);fwrite(buf,2,4096,stdout);}
  adl_close(p);return 0;
}
