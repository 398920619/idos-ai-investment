import argparse,os
parser=argparse.ArgumentParser(description='独立报告基础服务；仅本机访问')
parser.add_argument('--port',type=int,default=8045)
parser.add_argument('--data-dir')
args=parser.parse_args()
if not 1024<=args.port<=65535:parser.error('端口范围1024—65535')
if args.data_dir:os.environ['IDOS_REPORT_SERVICE_DATA_DIR']=args.data_dir
import uvicorn
uvicorn.run('report_service.api:app',host='127.0.0.1',port=args.port)
