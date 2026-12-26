"""Run actual HiFi cover state machine with a fake V3 firmware import."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
H=r"""
#ifndef MOCK_IMPORTS_H
#define MOCK_IMPORTS_H
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <limits.h>
typedef uint32_t aster_handle_t;
typedef struct { uint32_t size,version,filesize; } aster_stat_t;
typedef struct { uint32_t size,version; void *ptr; unsigned format,width,height,pitch; } aster_surface_buffer_t;
typedef struct {uint32_t size,version,dst_off,dst_span,cap_w,cap_h,out_w,out_h,flags,reserved;} aster_img_render_args_t;
enum {ASTER_OK=0,ASTER_EINVAL=-1,ASTER_ENOTSUP=-3,ASTER_EBUSY=-5,ASTER_ENOENT=-6,ASTER_EAGAIN=-15};
enum {ASTER_FS_SEEK_SET,ASTER_FS_O_RDONLY=1,ASTER_FS_O_WRONLY=2,ASTER_FS_O_CREAT=16,ASTER_FS_O_TRUNC=32,ASTER_PIXEL_RGB565=0x1002};
#define aster_snprintf snprintf
#define aster_printf printf
int aster_img_render(const char*,uint32_t,aster_img_render_args_t*,uint32_t);
int aster_fs_stat(const char*,uint32_t,aster_stat_t*,uint32_t);
int aster_fs_open(const char*,uint32_t,unsigned,aster_handle_t*);
int aster_fs_close(aster_handle_t);
int aster_fs_read(aster_handle_t,void*,uint32_t);
int aster_fs_write(aster_handle_t,const void*,uint32_t);
int aster_fs_seek(aster_handle_t,int32_t,int);
int aster_fs_mkdir(const char*,uint32_t);
int aster_fs_unlink(const char*,uint32_t);
int aster_surface_acquire(aster_handle_t,aster_surface_buffer_t*,uint32_t);
#endif
"""
C=r"""
#include <assert.h>
#include "cover.c"
static unsigned calls,opens,cancels,polls,token,mode;
static char last[256];
int aster_img_render(const char*p,uint32_t n,aster_img_render_args_t*a,uint32_t bytes){
    (void)n;assert(bytes==64 && a->version==3);calls++;
    hifi_cover_hw_args_t *b=(hifi_cover_hw_args_t*)a;
    if(b->reserved2==1){
        snprintf(last,sizeof(last),"%s",p);
        if(mode==1)return ASTER_EINVAL;
        if(mode==2){mode=0;return ASTER_EBUSY;}
        token=b->reserved;return ASTER_EAGAIN;
    }
    if(b->reserved2==3){cancels++;token=0;return 0;}
    assert(b->reserved2==2 && b->reserved==token);
    if(mode==3){mode=0;return ASTER_ENOENT;}
    if(++polls%2)return ASTER_EAGAIN;
    b->out_w=b->out_h=4;b->result_flags=1;token=0;return 0;
}
int aster_fs_stat(const char*a,uint32_t b,aster_stat_t*c,uint32_t d){(void)a;(void)b;(void)c;(void)d;opens++;return -1;}
int aster_fs_open(const char*a,uint32_t b,unsigned c,aster_handle_t*d){(void)a;(void)b;(void)c;(void)d;opens++;return -1;}
int aster_fs_close(aster_handle_t a){(void)a;return 0;}
int aster_fs_read(aster_handle_t a,void*b,uint32_t c){(void)a;(void)b;(void)c;opens++;return -1;}
int aster_fs_write(aster_handle_t a,const void*b,uint32_t c){(void)a;(void)b;(void)c;opens++;return -1;}
int aster_fs_seek(aster_handle_t a,int32_t b,int c){(void)a;(void)b;(void)c;opens++;return -1;}
int aster_fs_mkdir(const char*a,uint32_t b){(void)a;(void)b;opens++;return -1;}
int aster_fs_unlink(const char*a,uint32_t b){(void)a;(void)b;opens++;return -1;}
int aster_surface_acquire(aster_handle_t a,aster_surface_buffer_t*b,uint32_t c){(void)a;(void)b;(void)c;return -1;}
bool cover_jpeg_begin(aster_handle_t f,uint32_t o,uint32_t l,unsigned cap,uint16_t*p,uint8_t*w){
    (void)f;(void)o;(void)l;(void)cap;(void)p;(void)w;assert(0);return false;
}
int cover_jpeg_step(uint32_t*w,uint32_t*h){(void)w;(void)h;assert(0);return -1;}
int main(void){
    cover_select("/music/a.flac");
    assert(!cover_tick_protected(460)&&!strcmp(last,"/music/a.jpg"));
    assert(!cover_tick_protected(460)&&!cover_ready());
    assert(cover_tick_protected(460)&&cover_ready());
    cover_select("/music/b.flac");
    assert(!cover_tick_protected(460)&&!strcmp(last,"/music/b.jpg"));
    cover_select("/music/c.flac");
    assert(cancels==1&&cover_ready());
    mode=2;
    assert(!cover_tick_protected(460)&&phase==ASYNC_START);
    assert(!cover_tick_protected(460)&&phase==ASYNC_WAIT);
    mode=3;
    assert(!cover_tick_protected(460)&&phase==SIDECAR);
    assert(!cover_tick_protected(460)&&!strcmp(last,"/music/c.jpeg"));
    assert(!cover_tick_protected(460));
    assert(cover_tick_protected(460)&&cover_ready());
    cover_select("/music/old.flac");
    mode=1;
    assert(!cover_tick_protected(460)&&async_unsupported&&extension_index==0);
    unsigned before=calls;
    assert(!cover_tick_protected(460)&&calls==before);
    assert(!opens); /* Protected path never used guest filesystem. */
    cover_close();
    return 0;
}
"""
class AsyncCoverApp(unittest.TestCase):
    def test_protected_sidecars_and_legacy_firmware(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            (p/"aster").mkdir()
            (p/"aster_imports.h").write_text(H)
            (p/"aster/fs.h").write_text("#include <aster_imports.h>\n")
            for name in ("cover.c","cover.h","cover_jpeg.h"):
                shutil.copy(ROOT/"src"/name,p/name)
            (p/"test.c").write_text(C)
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-I",str(p),
                            str(p/"test.c"),"-o",str(p/"test")],check=True)
            subprocess.run([str(p/"test")],check=True)

if __name__=="__main__":
    unittest.main()
