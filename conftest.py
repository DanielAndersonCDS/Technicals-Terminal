import os, tempfile
os.environ["TT_LOG"]=os.path.join(tempfile.mkdtemp(),"experiments.csv")   # tests must not touch your log
os.environ["TT_BOT_LOG"]=os.path.join(tempfile.mkdtemp(),"bot_log.csv")
