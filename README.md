# Payman
Nfti
'Order: '+o.order_id+'<br>'+
   'Country: '+o.country+' / Route: '+o.status+'<br>'+
      'Amount: '+o.amount_wei+' wei<br>'+
         'Payment: '+(o.payment_tx||'Not paid')+'<br>'+
            'Assigned: '+(o.assigned_to||'Not assigned')+'<br>'+
               '<small>Created: '+o.created_at+'</small><br>'+
                  '<input class="assignee" placeholder="Assigned team / partner">'+
                     '<textarea class="result" placeholder="Delivery report / result"></textarea>'+
                        '<button class="start">Start execution</button>'+
                           '<button class="finish">Mark completed</button>';
                             d.querySelector('.start').onclick=()=>update(o.order_id,'processing',d,key);
                               d.querySelector('.finish').onclick=()=>update(o.order_id,'completed',d,key);
                                 box.appendChild(d);
                                  });
                                  }
                                  async function update(id,status,card,key){
                                   const assigned=card.querySelector('.assignee').value;
                                    const result=card.querySelector('.result').value;
                                     const r=await fetch('/admin/api/orders/'+id,{
                                       method:'PATCH',
                                         headers:{
                                            'Content-Type':'application/json',
                                               'X-Admin-Key':key
                                                 },
                                                   body:JSON.stringify({
                                                      status:status,
                                                         assigned_to:assigned,
                                                            delivery_result:result
                                                              })
                                                               });
                                                                const data=await r.json();
                                                                 alert(r.ok?'Updated: '+data.status:(data.error||'Error'));
                                                                  loadOrders();
                                                                  }
                                                                  </script>
                                                                  </body>
                                                                  </html>
                                                                  """


                                                                  @app.get("/admin")
                                                                  def admin_dashboard():
                                                                      return render_template_string(ADMIN_PAGE)


                                                                      # =====================================================
                                                                      # HEALTH CHECK
                                                                      # =====================================================

                                                                      @app.get("/health")
                                                                      def health():
                                                                          return jsonify({
                                                                                  "service": APP_NAME,
                                                                                          "status": "online",
                                                                                                  "network": "Ethereum Mainnet",
                                                                                                          "chain_id": CHAIN_ID
                                                                                                              })


                                                                                                              # =====================================================
                                                                                                              # START
                                                                                                              # =====================================================

                                                                                                              if name == "main":
                                                                                                                  network_check()

                                                                                                                      logging.info("%s starting", APP_NAME)

                                                                                                                          app.run(
                                                                                                                                  host="0.0.0.0",
                                                                                                                                          port=int(os.getenv("PORT", "8000")),
                                                                                                                                                  debug=False,
                                                                                                                                                          threaded=True
                                                                                                                                                              )