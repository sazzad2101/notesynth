"""
Simulated classmates for the ERP pilot class (4 Nov 2026): four students' notes for each of the 10 weeks, written
in four different styles, so a real student's uploaded notes have something to merge with - and sometimes clash with.

Deliberately planted, so the pilot can check NoteSynth (the answer key, also in docs/pilot/ERP-ANSWER-KEY.md):
  - ONE wrong fact in weeks 1-9 (a different student each time) -> should show as a disagreement (yellow), not be
    silently "corrected". Week 10 has none (a control week).
  - personal remarks ("so sleepy today") -> must never reach the class notes.
  - gaps: each student skips some points -> the class notes should still contain them from the others.
These are made-up students with @mail.apu.edu.my addresses; nobody real.
"""

STUDENTS = {   # key: (name, email)
    "aina": ("Aina Rahman", "aina.r@mail.apu.edu.my"),      # tidy, headings and full sentences
    "kevin": ("Kevin Lim", "kevin.l@mail.apu.edu.my"),      # short, abbreviations
    "priya": ("Priya Nair", "priya.n@mail.apu.edu.my"),     # detailed, examples
    "farid": ("Farid Zulkifli", "farid.z@mail.apu.edu.my"),  # sparse, personal remarks
}

NOTES = {
1: {
"aina": """# Introduction to ERP
ERP stands for Enterprise Resource Planning.
An ERP system is one integrated software system that all departments of a company use.
All modules share one central database, so data is entered once and everyone sees the same figures.
ERP grew out of MRP (material requirements planning) in the 1960s-70s, then MRP II in the 1980s, then ERP in the 1990s.
- Benefits: integration, real-time information, standard business processes
- Costs: expensive licences, long implementation, staff training
(my laptop died halfway, copied the last part from the slides)""",
"kevin": """ERP = Enterprise Resource Planning
1 system + 1 central DB for all depts
MRP came out in the 1990s, then MRP II, then ERP
MRP = planning materials for production
benefits: integration, real-time data
ask Priya for the slides""",
"priya": """Week 1 - What is ERP
ERP integrates the business processes of all departments (finance, HR, sales, production) in one system.
Example: when sales enters an order, production and finance see it immediately because there is one shared database.
History: MRP (1960s-70s) planned materials for manufacturing. MRP II (1980s) added capacity planning and finance. ERP (1990s) covers the whole enterprise.
Benefits: no duplicate data entry, real-time reporting, standardised processes, better decisions.
Drawbacks: high cost, long implementation, the company may have to change how it works.""",
"farid": """intro to ERP
one system for the whole company, one database
benefits = integration + real time info
so sleepy today lol""",
},
2: {
"aina": """# ERP architecture and components
An ERP system is made of modules (finance, HR, sales...) that all use one central database.
## Three-tier architecture
- Presentation tier: the user interface on the user's PC or browser
- Application tier: the application server, where the business logic runs
- Database tier: the database server that stores all the data
Two-tier puts the user interface and the business logic together on the client.
ERP can be installed on-premise (the company's own servers) or used from the cloud.""",
"kevin": """ERP architecture
modules + central DB
3-tier: presentation / application / database
app server = business logic
2-tier vs 3-tier: 3-tier scales better
on-prem vs cloud""",
"priya": """Week 2 - Architecture
Components: modules, central database, application layer, user interface.
Three-tier client-server: presentation layer (GUI), application layer (application server running the business rules), data layer (database server).
Example: SAP GUI is the presentation layer talking to the SAP application server, which talks to the database.
Three-tier is easier to scale: more application servers can be added when there are more users.
Deployment: on-premise, cloud (SaaS) or hybrid.""",
"farid": """architecture
3 tiers - presentation, application, database
in 3-tier the business logic runs on the client PC
cloud or on premise
(lecturer was late again)""",
},
3: {
"aina": """# Business processes and BPR
A business process is a set of activities that produces a result for a customer.
Order-to-cash: customer order -> delivery -> invoice -> payment.
Procure-to-pay: purchase requisition -> purchase order -> goods receipt -> invoice -> payment to supplier.
BPR (business process reengineering) means radically redesigning processes, an idea from Michael Hammer in 1990.
Companies either change their processes to fit the ERP's best practices, or customise the ERP - customising costs more and makes upgrades harder.""",
"kevin": """business processes
order to cash
procure to pay
BPR = radical redesign of processes
fit the process to the system vs customise the system
customise = $$$ + upgrade problems""",
"priya": """Week 3 - Business processes & BPR
Order-to-cash example: a customer orders 100 laptops, the warehouse ships them, finance sends the invoice and records the payment.
Procure-to-pay: buying from suppliers, from the purchase requisition to paying the supplier's invoice.
BPR (business process reengineering) was introduced by Michael Porter in 1990.
ERP systems come with "best practice" processes built in.
Gap analysis compares the company's current processes with what the ERP does.""",
"farid": """BPR - redesign the business processes
order to cash, procure to pay
don't customise too much
need to finish the tutorial before friday""",
},
4: {
"aina": """# ERP modules: Finance and HR
## Finance and accounting
- General ledger (GL): the main record of all financial transactions
- Accounts payable (AP): money the company owes its suppliers
- Accounts receivable (AR): money customers owe the company
## Human resources
- Payroll, recruitment, time and attendance, training records
Every module posts to the same database, so a sale automatically updates AR and the general ledger.""",
"kevin": """finance module
GL = main accounts
AP = money customers owe us
AR = money we get paid
HR module: payroll, recruitment, attendance""",
"priya": """Week 4 - Finance and HR modules
General ledger is the core of the finance module; every other module posts entries to it.
Accounts payable tracks supplier invoices the company has to pay. Accounts receivable tracks customer invoices waiting to be paid.
Example: when the warehouse receives goods from a supplier, AP gets an invoice to pay.
HR module: employee records, payroll, leave, recruitment, performance appraisal.
Payroll costs are posted to the general ledger automatically.""",
"farid": """finance + HR modules
general ledger
payroll is in HR
(skipped half of this, dentist)""",
},
5: {
"aina": """# SCM, manufacturing, sales and CRM
Supply chain management (SCM): planning and managing the flow of goods from suppliers to customers.
Production planning: what to make, how much and when (uses the bill of materials).
Sales and distribution: quotations, sales orders, delivery and billing.
CRM manages the company's suppliers and purchasing.
One customer order flows through sales -> production -> warehouse -> finance.""",
"kevin": """SCM - suppliers to customers
production planning + BOM
sales & distribution: quote, order, delivery, billing
CRM = customer relationship mgmt, customer data + marketing
1 order goes through all modules""",
"priya": """Week 5 - Operations modules
SCM covers procurement, inventory, warehousing and logistics.
Manufacturing / production planning uses the bill of materials (BOM) and the MRP run to plan production.
Sales and distribution handles the order: quotation, sales order, picking, delivery, invoice.
CRM (customer relationship management) keeps customer history, marketing campaigns and after-sales service.
Example: a customer orders 50 chairs -> SD creates the order -> production plans it -> warehouse ships -> finance bills.""",
"farid": """SCM, production, sales, CRM
CRM is about customers
BOM = bill of materials
ask kevin about the order flow diagram""",
},
6: {
"aina": """# Choosing an ERP system
Main vendors: SAP, Oracle, Microsoft Dynamics, and open source options such as Odoo.
Total cost of ownership (TCO) includes licences, hardware, implementation, training and years of maintenance.
Build vs buy: most companies buy a package rather than build their own.
The company sends vendors a request for proposal (RFP) with its requirements, then compares the answers.""",
"kevin": """choosing ERP
vendors: SAP, Oracle, MS Dynamics, Odoo
TCO = all costs over the years, not just licence
RFP to vendors
buy > build""",
"priya": """Week 6 - Selecting an ERP and a vendor
Steps: define requirements -> shortlist vendors -> RFP -> demos -> compare -> choose.
TCO: licence + hardware + implementation consultants + training + maintenance and upgrades over 5-10 years.
Implementation often costs more than the software licence itself.
Small businesses often choose cloud ERP like Odoo or Dynamics 365 Business Central.""",
"farid": """vendor selection
SAP, oracle
TCO is basically just the licence cost
RFP""",
},
7: {
"aina": """# ERP implementation
Life cycle: planning -> requirements -> design/configuration -> data migration -> testing -> training -> go-live -> support.
## Strategies
- Big bang: all modules go live at the same time
- Phased: modules or sites go live one after another
- Parallel: old and new systems run together for a while
SAP's methodology was called ASAP; the newer one is SAP Activate.""",
"kevin": """implementation
big bang = everything at once, high risk
phased = 1 module at a time, slower but safer
parallel = run old + new together, costly
data migration + testing before go-live""",
"priya": """Week 7 - Implementation
Strategies:
Big bang - the modules go live one by one, in stages.
Phased - roll out by module or by location.
Parallel - the old and new system run side by side until the new one is trusted.
Data migration: clean the old data before moving it, otherwise "garbage in, garbage out".
Testing: unit tests, integration tests, user acceptance testing before go-live.""",
"farid": """big bang, phased, parallel
go live
data migration""",
},
8: {
"aina": """# Change management and critical success factors
Users often resist a new ERP because their jobs change.
Change management: communication, training, involving users early.
Critical success factors: top management support, clear goals, a good project team, enough training, careful data migration.
Famous failure: Hershey's ERP went live in 1999 just before Halloween; it could not ship orders and lost sales.""",
"kevin": """change mgmt
user resistance
CSFs: top mgmt support, training, project team
Hershey failure in 2005 - couldnt deliver candy
Nike 2000 failure - SCM system""",
"priya": """Week 8 - People side of ERP
Most ERP failures are caused by people and organisational issues, not the software.
Critical success factors: top management commitment, project champion, user training, change management, realistic timeline.
Hershey (1999): rushed big-bang go-live before Halloween, orders could not be processed.
Nike (2000): demand planning system problems caused about 100 million USD in lost sales.""",
"farid": """change management
training is important
top management support
(group meeting after class)""",
},
9: {
"aina": """# Cloud ERP and extended ERP
In SaaS (cloud) ERP the company buys the servers and maintains them itself.
Cloud ERP is paid by subscription.
ERP II / extended ERP connects the ERP with suppliers and customers (e-business, portals).
Mobile access lets staff approve orders from their phones.""",
"kevin": """cloud ERP / SaaS
vendor hosts + maintains it, company pays subscription
less upfront cost
ERP II = extended ERP, links suppliers + customers""",
"priya": """Week 9 - Cloud and extended ERP
SaaS ERP: the vendor hosts the software and does upgrades and maintenance; the company pays a monthly or yearly subscription.
Advantages: low upfront cost, quick to start, automatic updates. Disadvantages: less customisation, data held by the vendor.
ERP II extends ERP outside the company: supplier portals, customer self-service, e-commerce integration.""",
"farid": """cloud ERP
subscription
ERP II
quiz next week!!""",
},
10: {
"aina": """# Post-implementation and future trends
After go-live: support, bug fixes, upgrades and further training.
Measure the benefits against the business case (cost savings, faster order processing).
Trends: built-in analytics and business intelligence, AI and automation, cloud ERP for small and medium businesses.""",
"kevin": """post implementation
maintenance + upgrades
measure benefits vs business case
trends: AI, analytics, cloud, SME ERP""",
"priya": """Week 10 - After go-live and the future
Post-implementation review: did the project deliver the expected benefits?
Continuous improvement and regular upgrades keep the system supported by the vendor.
Future: AI in ERP (forecasting, automatic invoice matching), real-time analytics dashboards, mobile ERP, more cloud adoption by SMEs.""",
"farid": """after go live - support and upgrades
AI + analytics
last lecture, revision next week""",
},
}

# What was planted, for checking the class notes afterwards (see docs/pilot/ERP-ANSWER-KEY.md)
PLANTED = {
    1: ("kevin", "MRP came out in the 1990s", "MRP: 1960s-70s (Aina, Priya)"),
    2: ("farid", "in 3-tier the business logic runs on the client PC", "on the application server (Aina, Kevin, Priya)"),
    3: ("priya", "BPR was introduced by Michael Porter in 1990", "Michael Hammer, 1990 (Aina)"),
    4: ("kevin", "AP = money customers owe us", "AP = money owed to suppliers (Aina, Priya)"),
    5: ("aina", "CRM manages the company's suppliers and purchasing", "CRM = customers (Kevin, Priya, Farid)"),
    6: ("farid", "TCO is basically just the licence cost", "TCO = all costs over the years (Aina, Kevin, Priya)"),
    7: ("priya", "Big bang - the modules go live one by one", "big bang = all at once (Aina, Kevin)"),
    8: ("kevin", "Hershey failure in 2005", "Hershey: 1999 (Aina, Priya)"),
    9: ("aina", "In SaaS ERP the company buys the servers and maintains them", "the vendor hosts it (Kevin, Priya)"),
}
