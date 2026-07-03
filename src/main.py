import sys

if sys.argv[1] == "server":
    import gevent

    from game_chat_room.server.main import Manager

    manager = Manager()
    manager.start()
    gevent.wait()
elif sys.argv[1] == "client":
    from game_chat_room.client.main import Client

    Client().run()
