import asyncio
import socket

import capnp
import pytest


async def test_wait_closed_local_close_and_multiple_waiters():
    async with capnp.kj_loop():
        read, write = socket.socketpair()
        try:
            stream = await capnp.AsyncIoStream.create_connection(sock=read)
            waiter = asyncio.create_task(stream.wait_closed())
            await asyncio.sleep(0)
            assert not waiter.done()
            stream.close()
            await asyncio.wait_for(waiter, timeout=2)
            await asyncio.wait_for(stream.wait_closed(), timeout=2)
            stream.close()
        finally:
            read.close()
            write.close()


async def test_cancelled_waiter_does_not_cancel_future():
    async with capnp.kj_loop():
        read, write = socket.socketpair()
        try:
            stream = await capnp.AsyncIoStream.create_connection(sock=read)
            waiter = asyncio.create_task(stream.wait_closed())
            await asyncio.sleep(0)
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiter
            next_waiter = asyncio.create_task(stream.wait_closed())
            stream.close()
            await asyncio.wait_for(next_waiter, timeout=2)
            await asyncio.wait_for(stream.wait_closed(), timeout=2)
        finally:
            read.close()
            write.close()
