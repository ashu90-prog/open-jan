"""Money: ICSE commercial maths, personal finance, and startup numbers."""
from .solver import table

table("money formulas", r"""
simple_interest | Simple interest | I = P*R*T/100 | I:interest; P:principal; R:rate:% a year; T:time:years | I=200,P=1000,R=10,T=2
compound_amount | Compound interest | A = P*(1 + R/100)**n | A:amount; P:principal; R:rate:% per period; n:periods | A=1210,P=1000,R=10,n=2
compound_interest_part | Interest earned by compounding | I = P*((1 + R/100)**n - 1) | I:interest; P:principal; R:rate:% per period; n:periods | I=210,P=1000,R=10,n=2
depreciation | Falling value | V = P*(1 - R/100)**n | V:value later; P:value now; R:fall:% a year; n:years | V=8100,P=10000,R=10,n=2
recurring_deposit_interest | Recurring deposit interest (ICSE) | I = P*n*(n+1)/24*R/100 | I:interest; P:monthly deposit; n:months; R:rate:% a year | I=1950,P=1000,n=24,R=7.8
recurring_deposit_maturity | Recurring deposit maturity (ICSE) | M = P*n + P*n*(n+1)/24*R/100 | M:maturity value; P:monthly deposit; n:months; R:rate:% a year | M=25950,P=1000,n=24,R=7.8
gst_amount | GST | G = P*r/100 | G:GST; P:price before GST; r:GST rate:% | G=180,P=1000,r=18
gst_inclusive_price | Price with GST | T = P*(1 + r/100) | T:price with GST; P:price before GST; r:GST rate:% | T=1180,P=1000,r=18
gst_payable | GST a dealer pays | N = O - I | N:GST payable; O:output tax; I:input tax credit | N=80,O=260,I=180
share_dividend | Dividend on shares (ICSE) | D = n*F*r/100 | D:dividend; n:shares; F:face value; r:dividend rate:% | D=1200,n=100,F=100,r=12
share_investment | Money invested in shares | I = n*M | I:investment; n:shares; M:market value | I=12000,n=100,M=120
share_return_percent | Return on shares (ICSE) | p = r*F/M | p:return:%; r:dividend rate:%; F:face value; M:market value | p=10,r=12,F=100,M=120
profit_percent | Profit percentage | p = (S-C)/C*100 | p:profit:%; S:selling price; C:cost price | p=25,S=125,C=100
discount_price | Price after a discount | S = M*(1 - d/100) | S:selling price; M:marked price; d:discount:% | S=80,M=100,d=20
markup_and_discount | Profit after markup and discount | p = (1 + m/100)*(1 - d/100)*100 - 100 | p:profit:%; m:markup:%; d:discount:% | p=12,m=40,d=20
loan_emi | EMI | E = P*(r/1200)*(1 + r/1200)**n/((1 + r/1200)**n - 1) | E:monthly payment; P:loan; r:rate:% a year; n:months | E=8884.88,P=100000,r=12,n=12
sip_future_value | SIP maturity | F = P*((1 + r/1200)**n - 1)/(r/1200)*(1 + r/1200) | F:future value; P:monthly amount; r:return:% a year; n:months | F=12809.33,P=1000,r=12,n=12
lump_sum_growth | Lump sum growth | F = P*(1 + r/100)**t | F:future value; P:invested; r:return:% a year; t:years | F=3105.85,P=1000,r=12,t=10
present_value | Present value | P = F/(1 + r/100)**t | P:worth today; F:amount later; r:rate:% a year; t:years | P=1000,F=1210,r=10,t=2
cagr | Compound annual growth rate | g = ((V/P)**(1/t) - 1)*100 | g:growth:% a year; V:final value; P:starting value; t:years | g=14.8698,V=2000,P=1000,t=5
real_return | Return after inflation | r = ((1 + n/100)/(1 + i/100) - 1)*100 | r:real return:%; n:nominal return:%; i:inflation:% | r=3.7736,n=10,i=6
inflation_price | Price after inflation | F = P*(1 + i/100)**t | F:future price; P:price now; i:inflation:% a year; t:years | F=179.0848,P=100,i=6,t=10
rule_of_72 | Rule of 72 | t = 72/r | t:years to double; r:return:% a year | t=9,r=8
effective_annual_rate | Effective annual rate | E = ((1 + r/(100*n))**n - 1)*100 | E:effective rate:%; r:stated rate:%; n:times compounded a year | E=12.6825,r=12,n=12
perpetuity_value | Value of a payment for ever | V = C/(r/100) | V:value; C:yearly payment; r:rate:% | V=10000,C=500,r=5
savings_rate | Savings rate | s = (I-E)/I*100 | s:saved:%; I:income; E:spending | s=30,I=1000,E=700
emergency_fund | Emergency fund | F = E*m | F:fund; E:monthly spending; m:months covered | F=60000,E=10000,m=6
financial_independence | Independence number | N = E/(w/100) | N:savings needed; E:yearly spending; w:withdrawal rate:% | N=7500000,E=300000,w=4
currency_convert_rate | Currency at a known rate | B = A*r | B:amount received; A:amount given; r:rate | B=8500,A=100,r=85
price_earnings | Price to earnings | R = P/E | R:P/E ratio; P:share price; E:earnings per share | R=20,P=400,E=20
dividend_yield | Dividend yield | y = D/P*100 | y:yield:%; D:dividend per share; P:share price | y=4,D=8,P=200
rental_yield | Rental yield | y = 12*r/P*100 | y:yield:%; r:monthly rent; P:property price | y=3,r=12500,P=5000000
unit_price | Unit price | u = P/q | u:price per unit; P:price; q:quantity | u=5,P=100,q=20
""")

table("startup formulas", r"""
gross_margin | Gross margin | g = (R-C)/R*100 | g:margin:%; R:revenue; C:cost of goods | g=70,R=1000,C=300
net_margin | Net margin | n = N/R*100 | n:margin:%; N:net profit; R:revenue | n=15,N=150,R=1000
break_even_units | Break-even units | Q = F/(p-v) | Q:units; F:fixed costs; p:price; v:variable cost per unit | Q=200,F=10000,p=80,v=30
price_for_margin | Price for a target margin | p = c/(1 - m/100) | p:price; c:cost; m:margin wanted:% | p=100,c=60,m=40
customer_acquisition_cost | Customer acquisition cost | C = S/n | C:cost per customer; S:sales and marketing spend; n:new customers | C=50,S=5000,n=100
lifetime_value | Customer lifetime value | L = A*g/100/(c/100) | L:lifetime value; A:revenue per user a month; g:gross margin:%; c:monthly churn:% | L=800,A=50,g=80,c=5
ltv_cac_ratio | LTV to CAC | R = L/C | R:ratio (3 or more is healthy); L:lifetime value; C:acquisition cost | R=4,L=800,C=200
cac_payback | CAC payback | m = C/(A*g/100) | m:months; C:acquisition cost; A:revenue per user a month; g:gross margin:% | m=5,C=200,A=50,g=80
churn_rate | Churn | c = l/s*100 | c:churn:%; l:customers lost; s:customers at the start | c=5,l=10,s=200
retention_after | Users left after some months | R = 100*(1 - c/100)**n | R:users left:%; c:monthly churn:%; n:months | R=54.036,c=5,n=12
runway_months | Runway | m = C/(B-R) | m:months left; C:cash; B:monthly spending; R:monthly revenue | m=10,C=500000,B=80000,R=30000
burn_multiple | Burn multiple | M = B/A | M:multiple (under 1.5 is good); B:net burn; A:net new yearly revenue | M=1.5,B=150000,A=100000
annual_recurring_revenue | ARR | A = 12*M | A:yearly recurring revenue; M:monthly recurring revenue | A=120000,M=10000
mrr_from_users | MRR | M = n*A | M:monthly revenue; n:paying users; A:revenue per user | M=10000,n=200,A=50
net_revenue_retention | Net revenue retention | N = (S + E - C)/S*100 | N:retention:%; S:starting MRR; E:expansion; C:lost and downgraded | N=110,S=1000,E=200,C=100
conversion_rate | Conversion rate | c = n/v*100 | c:conversion:%; n:conversions; v:visitors | c=3,n=30,v=1000
funnel_overall | Two-step funnel | o = a*b/100 | o:overall:%; a:first step:%; b:second step:% | o=2,a=20,b=10
visitors_needed | Traffic for a revenue goal | v = R/(p*c/100) | v:visitors; R:revenue goal; p:price; c:conversion:% | v=5000,R=10000,p=100,c=2
click_through_rate | Click-through rate | c = k/i*100 | c:CTR:%; k:clicks; i:impressions | c=2,k=20,i=1000
cost_per_click | Cost per click | c = S/k | c:cost per click; S:spend; k:clicks | c=5,S=1000,k=200
cost_per_mille | CPM | m = S/i*1000 | m:cost per 1000 views; S:spend; i:impressions | m=50,S=500,i=10000
return_on_ad_spend | Return on ad spend | R = V/S | R:ROAS; V:revenue from ads; S:ad spend | R=4,V=4000,S=1000
return_on_investment | Return on investment | r = (G-C)/C*100 | r:ROI:%; G:gained; C:cost | r=50,G=1500,C=1000
engagement_rate | Engagement rate | q = i/f*100 | q:engagement:%; i:interactions; f:followers or reach | q=5,i=50,f=1000
viral_coefficient | Viral coefficient | K = i*c/100 | K:new users per user; i:invites each sends; c:invite conversion:% | K=0.5,i=5,c=10
post_money_valuation | Post-money valuation | V = I/(q/100) | V:post-money value; I:investment; q:equity given:% | V=5000000,I=500000,q=10
pre_money_valuation | Pre-money valuation | P = V - I | P:pre-money; V:post-money; I:investment | P=4500000,V=5000000,I=500000
dilution_after_round | Founder share after a round | n = o*(1 - q/100) | n:share after:%; o:share before:%; q:equity sold:% | n=72,o=80,q=10
hourly_rate_freelance | Freelance hourly rate | r = (I+C)/(w*h) | r:rate; I:income wanted a year; C:yearly costs; w:weeks worked; h:billable hours a week | r=500,I=500000,C=50000,w=44,h=25
inventory_turnover | Inventory turnover | T = C/A | T:turns a year; C:cost of goods sold; A:average inventory | T=6,C=60000,A=10000
reorder_point | Reorder point | R = d*l + s | R:stock level to reorder at; d:daily demand; l:lead time:days; s:safety stock | R=70,d=10,l=5,s=20
economic_order_quantity | Economic order quantity | Q = sqrt(2*D*S/H) | Q:units per order; D:yearly demand; S:cost per order; H:holding cost per unit | Q=200,D=1000,S=40,H=2
nps_score | Net promoter score | N = p - d | N:NPS; p:promoters:%; d:detractors:% | N=40,p=60,d=20
price_elasticity | Price elasticity | E = q/p | E:elasticity; q:change in quantity:%; p:change in price:% | E=-2,q=-20,p=10
capacity_utilisation | Capacity utilisation | u = a/m*100 | u:utilisation:%; a:actual output; m:maximum output | u=80,a=80,m=100
""")
