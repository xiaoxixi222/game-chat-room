import sys

if sys.argv[1] == "server":
    from game_chat_room.server.main import main

    main()

elif sys.argv[1] == "client":
    from game_chat_room.client.main import Client

    Client().run()

elif sys.argv[1] == "ai_client":
    from game_chat_room.ai_client.main import AIClient

    AIClient().run()
