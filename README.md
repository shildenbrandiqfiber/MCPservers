 Files Created                                                                                                         
                                                                                                                        
  ┌────────────────┬────────────────────────────────────────────────────────────────┐                                   
  │      File      │                            Purpose                             │                                   
  ├────────────────┼────────────────────────────────────────────────────────────────┤                                   
  │ server.py      │ FastMCP server — the main entry point                          │                                   
  ├────────────────┼────────────────────────────────────────────────────────────────┤                                   
  │ smx_client.py  │ Async SMx REST API client (httpx-based, adapted from V2smxapi) │                                   
  ├────────────────┼────────────────────────────────────────────────────────────────┤                                   
  │ pyproject.toml │ Project config + dependencies                                  │                                   
  ├────────────────┼────────────────────────────────────────────────────────────────┤                                   
  │ .env.example   │ Template for required environment variables                    │                                 
  └────────────────┴────────────────────────────────────────────────────────────────┘                                   
   
  14 MCP Tools                                                                                                          
                                                                                                                      
  Read-only (safe):                                                                                                     
  - search_devices — Search/list OLT devices (supports wildcard filters)                                              
  - get_onts — List all ONTs on a device (optionally with IP addresses)                                                 
  - get_ont_config — Get full config for a local or global ONT         
  - get_services — Get services on an ONT                                                                               
  - get_l3hosts — Get DHCP lease entries (IP lookup)                                                                  
  - get_throttle_info — Get current + default rate limit config                                                         
                                                                                                                        
  Write operations:                                                                                                     
  - create_ont — Create a new ONT                                                                                       
  - delete_ont — Delete a local or global ONT                                                                           
  - create_service — Create a service on an ONT             
  - delete_service — Delete a service                                                                                   
  - reboot_ont — Reboot an ONT       
  - update_throttle — Update API rate limit                                                                             
                                                            
  Workflow tools (multi-step):                                                                                          
  - convert_ont_to_global — Full local-to-global conversion workflow (with dry_run support)
  - convert_ont_to_local — Full global-to-local conversion workflow (with dry_run support)                              
                                                            
  Usage                                                                                                                 
                                                            
  Set environment variables and run:                                                                                    
   
  export SMX_HOST=192.168.200.5                                                                                         
  export SMX_PORT=18443                                                                                                 
  export SMX_USERNAME=smxapi
  export SMX_PASSWORD=yourpassword                                                                                      
  python server.py                                          
                                                                                                                        
  To add to Claude Desktop config (claude_desktop_config.json):                                                         
                                                                                                                        
  {                                                                                                                     
    "mcpServers": {                                         
      "calix-smx": {
        "command": "python",                                                                                            
        "args": ["/Users/shildenbrand/Projects/MCPservers/CalixSMX/server.py"],
        "env": {                                                                                                        
          "SMX_HOST": "192.168.200.5",                      
          "SMX_PORT": "18443",                                                                                          
          "SMX_USERNAME": "smxapi",                         
          "SMX_PASSWORD": "yourpassword",
          "SMX_VERIFY_SSL": "false"                                                                                     
        }
      }                                                                                                                 
    }                                                       
  }



## To Install System Wide

  claude mcp add calix-smx \                                                                                            
    -s user \                                                                                                           
    -e SMX_HOST=<smx-server-ip> \                             
    -e SMX_PORT=18443 \                                                                                                 
    -e SMX_USERNAME=smxapi \                                                                                            
    -e SMX_PASSWORD=yourpassword \
    -e SMX_VERIFY_SSL=false \                                                                                           
    -- calix-smx-mcp                                        

