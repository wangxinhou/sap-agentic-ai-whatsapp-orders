import azure.functions as func

app = func.FunctionApp()

# Register blueprints
from ingestion.whatsapp_webhook import bp as webhook_bp
from workers.ai_worker import bp as ai_bp
from workers.sap_result_consumer import bp as sap_result_bp
    
app.register_blueprint(webhook_bp)
app.register_blueprint(ai_bp)
app.register_blueprint(sap_result_bp)