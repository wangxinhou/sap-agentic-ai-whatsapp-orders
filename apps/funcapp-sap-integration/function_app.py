import azure.functions as func
from config.settings import settings

app = func.FunctionApp()

@app.function_name(name="sap_worker")
@app.queue_trigger(
    arg_name="msg",
    queue_name=settings.QUEUE_ORDER_DRAFT,
    connection="AzureWebJobsStorage"
)
def sap_worker(msg: func.QueueMessage):
    from workers.sap_worker import handle_order_draft
    handle_order_draft(msg)